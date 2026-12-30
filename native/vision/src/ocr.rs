use std::path::{Path, PathBuf};
use std::sync::Mutex;

use image::{imageops, Rgb, RgbImage};
use ndarray::{Axis, Ix2, Ix3, Ix4};
use oar_ocr::processors::{BoundingBox, DBPostProcess, ImageScaleInfo};
use oar_ocr::utils::transform::get_rotate_crop_image;
use ort::{environment::Environment, session::Session, value::Tensor};
use pyo3::buffer::PyBuffer;
use pyo3::exceptions::{PyRuntimeError, PyValueError};
use pyo3::prelude::*;

const DETECT_MIN_SIDE: u32 = 576;
const LINE_HEIGHT: usize = 48;
const RECOGNITION_WIDTH: usize = 320;
const ORIENTATION_WIDTH: usize = 192;
const CROP_BATCH: usize = 6;
static ENVIRONMENT: Mutex<Option<(PathBuf, Environment)>> = Mutex::new(None);
type Reading = (String, f32, Option<Vec<(f32, f32)>>);

#[pyclass]
pub struct CpuOcr {
    environment: Environment,
    recognizer: Session,
    labels: Vec<String>,
    detection_path: PathBuf,
    orientation_path: PathBuf,
    full: Option<FullOcr>,
}

struct FullOcr {
    detector: Session,
    orientation: Session,
    postprocess: DBPostProcess,
}

#[pymethods]
impl CpuOcr {
    #[new]
    fn new(
        py: Python<'_>,
        runtime: PathBuf,
        detection: PathBuf,
        recognition: PathBuf,
        orientation: PathBuf,
        dictionary: PathBuf,
    ) -> PyResult<Self> {
        py.detach(move || {
            let data = std::fs::read_to_string(&dictionary)
                .map_err(|error| ocr_error("read character dictionary", &dictionary, error))?;
            let mut labels = vec![String::new()];
            labels.extend(data.lines().map(str::to_owned));
            labels.push(" ".to_owned());

            let environment = cpu_environment(&runtime)?;
            let recognizer = load_session(&environment, &recognition)?;
            Ok(Self {
                environment,
                recognizer,
                labels,
                detection_path: detection,
                orientation_path: orientation,
                full: None,
            })
        })
    }

    fn read_line(&mut self, py: Python<'_>, frame: &Bound<'_, PyAny>) -> PyResult<Vec<Reading>> {
        let Some(frame) = bgr_frame_to_rgb(py, frame)? else {
            return Ok(Vec::new());
        };
        py.detach(|| {
            let frame = normalize_page(frame);
            let mut readings = recognize(&mut self.recognizer, &self.labels, &[&frame])?;
            Ok(readings
                .pop()
                .filter(|(text, _)| !text.trim().is_empty())
                .map(|(text, score)| (text, score, None))
                .into_iter()
                .collect())
        })
    }

    fn read_regions(&mut self, py: Python<'_>, frame: &Bound<'_, PyAny>) -> PyResult<Vec<Reading>> {
        let Some(frame) = bgr_frame_to_rgb(py, frame)? else {
            return Ok(Vec::new());
        };
        py.detach(|| self.read_full_frame(frame))
    }
}

fn ocr_error(action: &str, path: &Path, error: impl std::fmt::Display) -> PyErr {
    PyRuntimeError::new_err(format!("Could not {action} at {}: {error}", path.display()))
}

fn inference_error(stage: &str, error: impl std::fmt::Display) -> PyErr {
    PyRuntimeError::new_err(format!("Rust CPU OCR {stage} failed: {error}"))
}

fn cpu_environment(path: &Path) -> PyResult<Environment> {
    let path = path
        .canonicalize()
        .map_err(|error| ocr_error("locate CPU ONNX Runtime", path, error))?;
    let mut slot = ENVIRONMENT
        .lock()
        .map_err(|error| inference_error("environment", error))?;
    if let Some((loaded, environment)) = slot.as_ref() {
        if loaded != &path {
            return Err(ocr_error(
                "load CPU ONNX Runtime",
                &path,
                "a different runtime is already loaded",
            ));
        }
        return Ok(environment.clone());
    }
    let environment = ort::init_from(&path)
        .map_err(|error| ocr_error("load CPU ONNX Runtime", &path, error))?
        .build()
        .map_err(|error| ocr_error("initialize CPU ONNX Runtime", &path, error))?;
    *slot = Some((path, environment.clone()));
    Ok(environment)
}

fn load_session(environment: &Environment, path: &Path) -> PyResult<Session> {
    let fail = |error| ocr_error("load OCR model", path, error);
    Session::builder(environment)
        .map_err(fail)?
        .with_intra_threads(4)
        .map_err(|error| ocr_error("configure OCR model", path, error))?
        .with_execution_providers([ort::ep::CPU::default().build()])
        .map_err(|error| ocr_error("configure CPU OCR", path, error))?
        .commit_from_file(path)
        .map_err(fail)
}

fn bgr_frame_to_rgb(py: Python<'_>, frame: &Bound<'_, PyAny>) -> PyResult<Option<RgbImage>> {
    let buffer = PyBuffer::<u8>::get(frame)?;
    let (height, width, gray) = match buffer.shape() {
        &[h, w, 3] => (h, w, false),
        &[h, w] => (h, w, true),
        _ => {
            return Err(PyValueError::new_err(
                "OCR expects an H×W grayscale or H×W×3 BGR uint8 image",
            ))
        }
    };
    if width == 0 || height == 0 {
        return Ok(None);
    }
    let width = u32::try_from(width).map_err(|_| PyValueError::new_err("OCR image is too wide"))?;
    let height =
        u32::try_from(height).map_err(|_| PyValueError::new_err("OCR image is too tall"))?;
    let mut pixels = buffer.to_vec(py)?;
    if gray {
        pixels = pixels.into_iter().flat_map(|value| [value; 3]).collect();
    } else {
        for pixel in pixels.chunks_exact_mut(3) {
            pixel.swap(0, 2);
        }
    }
    RgbImage::from_raw(width, height, pixels)
        .map(Some)
        .ok_or_else(|| PyValueError::new_err("Invalid OCR image dimensions"))
}

fn normalize_page(frame: RgbImage) -> RgbImage {
    let longest = frame.width().max(frame.height());
    let shortest = frame.width().min(frame.height());
    if longest > 2000 {
        resize_to_stride(&frame, 2000.0 / f64::from(longest))
    } else if shortest < 30 {
        resize_to_stride(&frame, 30.0 / f64::from(shortest))
    } else {
        frame
    }
}

fn resize_to_stride(frame: &RgbImage, factor: f64) -> RgbImage {
    let align = |side| {
        ((f64::from(side) * factor).floor() / 32.0)
            .round_ties_even()
            .max(1.0) as u32
            * 32
    };
    resize_linear(frame, align(frame.width()), align(frame.height()))
}

// Half-pixel bilinear interpolation keeps model inputs consistent when reducing a game crop.
fn resize_linear(image: &RgbImage, width: u32, height: u32) -> RgbImage {
    if image.dimensions() == (width, height) {
        return image.clone();
    }
    fn positions(src: u32, dst: u32) -> Vec<(u32, u32, f64)> {
        let scale = f64::from(src) / f64::from(dst);
        (0..dst)
            .map(|i| {
                let x = ((f64::from(i) + 0.5) * scale - 0.5).clamp(0.0, f64::from(src - 1));
                let low = x as u32;
                (low, (low + 1).min(src - 1), x.fract())
            })
            .collect()
    }
    let columns = positions(image.width(), width);
    let rows = positions(image.height(), height);
    RgbImage::from_fn(width, height, |x, y| {
        let (x0, x1, xf) = columns[x as usize];
        let (y0, y1, yf) = rows[y as usize];
        let (a, b) = (image.get_pixel(x0, y0), image.get_pixel(x1, y0));
        let (c, d) = (image.get_pixel(x0, y1), image.get_pixel(x1, y1));
        Rgb(std::array::from_fn(|channel| {
            let top = f64::from(a[channel]) * (1.0 - xf) + f64::from(b[channel]) * xf;
            let bottom = f64::from(c[channel]) * (1.0 - xf) + f64::from(d[channel]) * xf;
            (top * (1.0 - yf) + bottom * yf).round_ties_even() as u8
        }))
    })
}

fn pad_for_detection(frame: RgbImage) -> (RgbImage, u32) {
    let (width, height) = frame.dimensions();
    if height > 30 && width <= height.saturating_mul(8) {
        return (frame, 0);
    }
    let padding = (2 * (width / 8).max(30)).abs_diff(height) / 2;
    let mut padded = RgbImage::new(width, height + 2 * padding);
    imageops::replace(&mut padded, &frame, 0, i64::from(padding));
    (padded, padding)
}

fn tensor_planes(image: &RgbImage, tensor_width: usize, dest: &mut [f32]) {
    let plane_size = tensor_width * image.height() as usize;
    for (channel, plane) in dest.chunks_exact_mut(plane_size).enumerate() {
        for (y, row) in plane.chunks_exact_mut(tensor_width).enumerate() {
            for (x, pixel) in row.iter_mut().take(image.width() as usize).enumerate() {
                *pixel = (f32::from(image.get_pixel(x as u32, y as u32)[2 - channel]) / 255.0
                    - 0.5)
                    * 2.0;
            }
        }
    }
}

fn line_ratio(image: &RgbImage) -> f64 {
    f64::from(image.width()) / f64::from(image.height())
}

fn line_tensor(images: &[&RgbImage], width: usize, stage: &str) -> PyResult<Tensor<f32>> {
    let image_len = 3 * LINE_HEIGHT * width;
    let mut data = vec![0.0; images.len() * image_len];
    for (image, dest) in images.iter().zip(data.chunks_exact_mut(image_len)) {
        let resized_width =
            ((LINE_HEIGHT as f64 * line_ratio(image)).ceil() as usize).clamp(1, width);
        let resized = resize_linear(image, resized_width as u32, LINE_HEIGHT as u32);
        tensor_planes(&resized, width, dest);
    }
    Tensor::from_array(([images.len(), 3, LINE_HEIGHT, width], data))
        .map_err(|error| inference_error(stage, error))
}

fn recognize(
    session: &mut Session,
    labels: &[String],
    lines: &[&RgbImage],
) -> PyResult<Vec<(String, f32)>> {
    let width = lines
        .iter()
        .map(|line| (LINE_HEIGHT as f64 * line_ratio(line)) as usize)
        .max()
        .unwrap_or_default()
        .max(RECOGNITION_WIDTH);
    let input = line_tensor(lines, width, "recognizer input")?;
    let fail = |error| inference_error("recognition", error);
    let result = session.run(ort::inputs![input]).map_err(fail)?;
    let output = result[0]
        .try_extract_array::<f32>()
        .map_err(fail)?
        .into_dimensionality::<Ix3>()
        .map_err(|error| inference_error("recognizer output", error))?;
    if output.shape()[0] != lines.len() || output.shape()[2] != labels.len() {
        return Err(inference_error(
            "recognizer output",
            "model classes do not match the character dictionary",
        ));
    }
    Ok(output
        .axis_iter(Axis(0))
        .map(|line| {
            let mut text = String::new();
            let mut previous = 0;
            let mut sum = 0.0f32;
            let mut letters = 0;
            for timestep in line.axis_iter(Axis(0)) {
                let (mut symbol, mut score) = (0, timestep[0]);
                for (index, &candidate) in timestep.iter().enumerate().skip(1) {
                    if candidate > score {
                        (symbol, score) = (index, candidate);
                    }
                }
                if symbol != 0 && previous != symbol {
                    text.push_str(&labels[symbol]);
                    sum += score;
                    letters += 1;
                }
                previous = symbol;
            }
            (text, sum / letters.max(1) as f32)
        })
        .collect())
}

impl FullOcr {
    fn detect(&mut self, padded: &RgbImage) -> PyResult<Vec<BoundingBox>> {
        let min_side = padded.height().min(padded.width());
        let resized = resize_to_stride(
            padded,
            f64::from(DETECT_MIN_SIDE.max(min_side)) / f64::from(min_side),
        );
        let (height, width) = (resized.height() as usize, resized.width() as usize);
        let mut data = vec![0.0; 3 * height * width];
        tensor_planes(&resized, width, &mut data);
        let fail = |error| inference_error("detection", error);
        let input = Tensor::from_array(([1, 3, height, width], data)).map_err(fail)?;
        let result = self.detector.run(ort::inputs![input]).map_err(fail)?;
        let output = result[0]
            .try_extract_array::<f32>()
            .map_err(fail)?
            .into_dimensionality::<Ix4>()
            .map_err(|error| inference_error("detector output", error))?;
        let (frame_height, frame_width) = (padded.height() as f32, padded.width() as f32);
        let info = ImageScaleInfo::new(
            frame_height,
            frame_width,
            height as f32 / frame_height,
            width as f32 / frame_width,
        );
        let (mut boxes, _) = self.postprocess.apply(&output.to_owned(), vec![info], None);
        let mut boxes = boxes.pop().unwrap_or_default();
        for bbox in &mut boxes {
            for point in &mut bbox.points {
                point.x = point.x.round_ties_even().clamp(0.0, frame_width - 1.0);
                point.y = point.y.round_ties_even().clamp(0.0, frame_height - 1.0);
            }
        }
        boxes.retain(|bbox| bbox.points.len() == 4 && bbox.width() > 3.0 && bbox.height() > 3.0);
        // Group adjacent top edges into rows, then read each row left to right.
        boxes.sort_by(|a, b| a.points[0].y.total_cmp(&b.points[0].y));
        let mut start = 0;
        for i in 1..=boxes.len() {
            if i == boxes.len() || boxes[i].points[0].y - boxes[i - 1].points[0].y >= 10.0 {
                boxes[start..i].sort_by(|a, b| a.points[0].x.total_cmp(&b.points[0].x));
                start = i;
            }
        }
        Ok(boxes)
    }

    fn orient(&mut self, lines: &[&RgbImage]) -> PyResult<Vec<bool>> {
        let input = line_tensor(lines, ORIENTATION_WIDTH, "orientation input")?;
        let fail = |error| inference_error("line orientation", error);
        let result = self.orientation.run(ort::inputs![input]).map_err(fail)?;
        let output = result[0]
            .try_extract_array::<f32>()
            .map_err(fail)?
            .into_dimensionality::<Ix2>()
            .map_err(|error| inference_error("orientation output", error))?;
        if output.dim() != (lines.len(), 2) {
            return Err(inference_error(
                "orientation output",
                "expected two orientation scores per line",
            ));
        }
        Ok(output
            .rows()
            .into_iter()
            .map(|row| row[1] > 0.9 && row[1] > row[0])
            .collect())
    }
}

impl CpuOcr {
    fn read_full_frame(&mut self, frame: RgbImage) -> PyResult<Vec<Reading>> {
        if self.full.is_none() {
            self.full = Some(FullOcr {
                detector: load_session(&self.environment, &self.detection_path)?,
                orientation: load_session(&self.environment, &self.orientation_path)?,
                postprocess: DBPostProcess::new(
                    Some(0.3),
                    Some(0.5),
                    None,
                    Some(1.6),
                    Some(true),
                    None,
                    None,
                ),
            });
        }
        let full = self.full.as_mut().expect("full OCR initialized");
        let (width, height) = frame.dimensions();
        let page = normalize_page(frame);
        let x_scale = f64::from(width) / f64::from(page.width());
        let y_scale = f64::from(height) / f64::from(page.height());
        let (page, padding) = pad_for_detection(page);
        let boxes = full.detect(&page)?;
        let mut lines: Vec<_> = boxes
            .into_iter()
            .filter_map(|bbox| {
                get_rotate_crop_image(&page, &bbox.points)
                    .ok()
                    .map(|crop| (bbox, crop))
            })
            .collect();
        let mut order: Vec<_> = (0..lines.len()).collect();
        order.sort_by(|&a, &b| line_ratio(&lines[a].1).total_cmp(&line_ratio(&lines[b].1)));
        for batch in order.chunks(CROP_BATCH) {
            let crops: Vec<_> = batch.iter().map(|&i| &lines[i].1).collect();
            for (&i, rotate) in batch.iter().zip(full.orient(&crops)?) {
                if rotate {
                    lines[i].1 = imageops::rotate180(&lines[i].1);
                }
            }
        }
        order.sort_by(|&a, &b| line_ratio(&lines[a].1).total_cmp(&line_ratio(&lines[b].1)));
        let mut readings = vec![(String::new(), 0.0); lines.len()];
        for batch in order.chunks(CROP_BATCH) {
            let crops: Vec<_> = batch.iter().map(|&i| &lines[i].1).collect();
            for (&i, reading) in
                batch
                    .iter()
                    .zip(recognize(&mut self.recognizer, &self.labels, &crops)?)
            {
                readings[i] = reading;
            }
        }
        Ok(lines
            .into_iter()
            .zip(readings)
            .filter_map(|((bbox, _), (text, score))| {
                if text.trim().is_empty() || score < 0.5 {
                    return None;
                }
                let quad = bbox
                    .points
                    .iter()
                    .map(|point| {
                        let x = (f64::from(point.x) * x_scale).clamp(0.0, f64::from(width));
                        let y = ((f64::from(point.y) - f64::from(padding)) * y_scale)
                            .clamp(0.0, f64::from(height));
                        (x as f32, y as f32)
                    })
                    .collect();
                Some((text, score, Some(quad)))
            })
            .collect())
    }
}
