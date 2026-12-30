use std::cell::RefCell;
use std::sync::Arc;

use pyo3::buffer::PyBuffer;
use pyo3::exceptions::PyValueError;
use pyo3::prelude::*;
use realfft::{ComplexToReal, RealFftPlanner, RealToComplex};
use rustfft::{num_complex::Complex32, Fft, FftPlanner};

type Match = (f32, (usize, usize));
const NO_MATCH: Match = (-1.0, (0, 0));
const DIRECT_PRODUCTS: usize = 1_000_000;

#[derive(Clone, Copy)]
pub(crate) struct GrayView<'a> {
    data: &'a [u8],
    pub(crate) width: usize,
    pub(crate) height: usize,
    stride: usize,
}

impl GrayView<'_> {
    pub(crate) fn row(&self, y: usize) -> &[u8] {
        let start = y * self.stride;
        &self.data[start..start + self.width]
    }

    fn moments(&self) -> Moments {
        let mut moments = Moments::default();
        for y in 0..self.height {
            for &p in self.row(y) {
                moments.add(p);
            }
        }
        moments
    }
}

pub(crate) struct GrayImage {
    data: Vec<u8>,
    width: usize,
    height: usize,
}

impl GrayImage {
    pub(crate) fn from_python(py: Python<'_>, image: &Bound<'_, PyAny>) -> PyResult<Self> {
        let buffer = PyBuffer::<u8>::get(image)?;
        let &[height, width] = buffer.shape() else {
            return Err(PyValueError::new_err("Expected a 2D grayscale uint8 image"));
        };
        let data = if width == 0 || height == 0 {
            Vec::new()
        } else if !buffer.is_c_contiguous()
            && buffer.strides()[1] == 1
            && buffer.suboffsets().is_none()
        {
            let mut data = vec![0; buffer.len_bytes()];
            for (y, row) in data.chunks_exact_mut(width).enumerate() {
                // The exporter is pinned and the last dimension is contiguous.
                // Read only the logical row, including for a reversed row stride.
                unsafe {
                    std::ptr::copy_nonoverlapping(
                        buffer.get_ptr(&[y, 0]).cast::<u8>(),
                        row.as_mut_ptr(),
                        width,
                    );
                }
            }
            data
        } else {
            buffer.to_vec(py)?
        };
        Ok(Self {
            data,
            width,
            height,
        })
    }

    pub(crate) fn view(&self) -> GrayView<'_> {
        GrayView {
            data: &self.data,
            width: self.width,
            height: self.height,
            stride: self.width,
        }
    }
}

#[derive(Clone, Copy, Default)]
struct Moments {
    sum: u64,
    squares: u64,
}

impl Moments {
    fn add(&mut self, value: u8) {
        let value = u64::from(value);
        self.sum += value;
        self.squares += value * value;
    }

    fn variance(self, count: f64) -> f64 {
        self.squares as f64 - (self.sum as f64).powi(2) / count
    }

    fn is_uniform(self, count: usize) -> bool {
        u128::from(self.squares) * count as u128 == u128::from(self.sum).pow(2)
    }
}

struct Integral {
    moments: Vec<Moments>,
    stride: usize,
}

impl Integral {
    fn new(frame: GrayView<'_>) -> Self {
        let stride = frame.width + 1;
        let mut moments = vec![Moments::default(); stride * (frame.height + 1)];
        for y in 0..frame.height {
            let (above, below) = moments.split_at_mut((y + 1) * stride);
            let previous = &above[y * stride + 1..];
            let mut running = Moments::default();
            for ((&pixel, prefix), cell) in
                frame.row(y).iter().zip(previous).zip(&mut below[1..stride])
            {
                running.add(pixel);
                *cell = Moments {
                    sum: prefix.sum + running.sum,
                    squares: prefix.squares + running.squares,
                };
            }
        }
        Self { moments, stride }
    }

    fn window(&self, x: usize, y: usize, width: usize, height: usize) -> Moments {
        let top = y * self.stride + x;
        let bottom = top + height * self.stride;
        let a = self.moments[top];
        let b = self.moments[top + width];
        let c = self.moments[bottom];
        let d = self.moments[bottom + width];
        Moments {
            sum: (d.sum - c.sum) - (b.sum - a.sum),
            squares: (d.squares - c.squares) - (b.squares - a.squares),
        }
    }
}

fn dot(frame: GrayView<'_>, template: GrayView<'_>, x: usize, y: usize) -> u64 {
    (0..template.height)
        .map(|row| {
            frame.row(y + row)[x..x + template.width]
                .iter()
                .zip(template.row(row))
                .map(|(&a, &b)| u64::from(a) * u64::from(b))
                .sum::<u64>()
        })
        .sum()
}

fn standard_deviation(values: Moments, count: f64) -> f64 {
    let variance = values.variance(count);
    // Treat almost-constant windows like OpenCV does before division.
    if variance <= (10.0 * f64::from(f32::EPSILON) * values.squares as f64).min(0.5) {
        0.0
    } else {
        variance.sqrt()
    }
}

fn score_window(
    frame: GrayView<'_>,
    template: GrayView<'_>,
    x: usize,
    y: usize,
    values: Moments,
    template_mean: f64,
    denominator: f64,
) -> f32 {
    if denominator == 0.0 {
        0.0
    } else {
        let covariance = dot(frame, template, x, y) as f64 - values.sum as f64 * template_mean;
        (covariance / denominator).clamp(-1.0, 1.0) as f32
    }
}

#[pyclass]
pub struct FrameMatcher {
    frame: GrayImage,
    integral: Option<Integral>,
    frequency: Option<FrequencyMatch>,
}

#[pymethods]
impl FrameMatcher {
    #[new]
    fn new(py: Python<'_>, frame: &Bound<'_, PyAny>) -> PyResult<Self> {
        Ok(Self {
            frame: GrayImage::from_python(py, frame)?,
            integral: None,
            frequency: None,
        })
    }

    fn strongest_match(&mut self, py: Python<'_>, template: &Bound<'_, PyAny>) -> PyResult<Match> {
        let template = GrayImage::from_python(py, template)?;
        Ok(py.detach(|| self.match_frame(template.view())))
    }
}

#[pyfunction]
pub fn match_template(
    py: Python<'_>,
    frame: &Bound<'_, PyAny>,
    template: &Bound<'_, PyAny>,
) -> PyResult<Match> {
    FrameMatcher::new(py, frame)?.strongest_match(py, template)
}

impl FrameMatcher {
    fn match_frame(&mut self, template: GrayView<'_>) -> Match {
        let frame = self.frame.view();
        if template.width == 0
            || template.height == 0
            || template.width > frame.width
            || template.height > frame.height
        {
            return NO_MATCH;
        }
        let pixels = template.width * template.height;
        let count = pixels as f64;
        let moments = template.moments();
        if moments.is_uniform(pixels) {
            return (1.0, (0, 0));
        }
        let template_mean = moments.sum as f64 / count;
        let template_norm = moments.variance(count).sqrt();
        let out_width = frame.width - template.width + 1;
        let out_height = frame.height - template.height + 1;
        if out_width == 1 && out_height == 1 {
            let values = frame.moments();
            let norm = standard_deviation(values, count) * template_norm;
            return (
                score_window(frame, template, 0, 0, values, template_mean, norm),
                (0, 0),
            );
        }
        let integral = self.integral.get_or_insert_with(|| Integral::new(frame));
        if integral
            .window(0, 0, frame.width, frame.height)
            .is_uniform(frame.width * frame.height)
        {
            return (0.0, (0, 0));
        }
        let frequency =
            if out_width.saturating_mul(out_height).saturating_mul(pixels) > DIRECT_PRODUCTS {
                Some(
                    self.frequency
                        .get_or_insert_with(|| FrequencyMatch::new(frame)),
                )
            } else {
                None
            };
        let mut best = NO_MATCH;
        if let Some(frequency) = frequency {
            frequency.correlate(template, template_mean);
            for y in 0..out_height {
                for (x, &numerator) in frequency.next_row(y).iter().take(out_width).enumerate() {
                    let values = integral.window(x, y, template.width, template.height);
                    let norm = standard_deviation(values, count) * template_norm;
                    let estimate = if norm == 0.0 {
                        0.0
                    } else {
                        f64::from(numerator) / norm
                    };
                    // FFT roundoff can shuffle equal peaks. Rescore contenders with the
                    // integer dot product, so equal scores retain their scan order.
                    if estimate + 0.00002 >= f64::from(best.0) {
                        let score =
                            score_window(frame, template, x, y, values, template_mean, norm);
                        if score > best.0 {
                            best = (score, (x, y));
                        }
                    }
                }
            }
        } else {
            for y in 0..out_height {
                for x in 0..out_width {
                    let values = integral.window(x, y, template.width, template.height);
                    let norm = standard_deviation(values, count) * template_norm;
                    let score = score_window(frame, template, x, y, values, template_mean, norm);
                    if score > best.0 {
                        best = (score, (x, y));
                    }
                }
            }
        }
        best
    }
}

thread_local! {
    static REAL_PLANS: RefCell<RealFftPlanner<f32>> = RefCell::new(RealFftPlanner::new());
    static COMPLEX_PLANS: RefCell<FftPlanner<f32>> = RefCell::new(FftPlanner::new());
}

struct FrequencyMatch {
    width: usize,
    height: usize,
    bins: usize,
    forward_row: Arc<dyn RealToComplex<f32>>,
    inverse_row: Arc<dyn ComplexToReal<f32>>,
    forward_col: Arc<dyn Fft<f32>>,
    inverse_col: Arc<dyn Fft<f32>>,
    scratch: Vec<Complex32>,
    frame_spectrum: Vec<Complex32>,
    columns: Vec<Complex32>,
    rows: Vec<Complex32>,
    signal: Vec<f32>,
}

fn fft_length(minimum: usize) -> usize {
    let step = if minimum < 32 { 2 } else { 8 };
    (minimum.next_multiple_of(step)..)
        .step_by(step)
        .find(|&length| {
            let mut remaining = length;
            for prime in [2, 3, 5] {
                while remaining.is_multiple_of(prime) {
                    remaining /= prime;
                }
            }
            remaining == 1
        })
        .expect("powers of two are valid FFT dimensions")
}

impl FrequencyMatch {
    fn new(frame: GrayView<'_>) -> Self {
        // A circular correlation is exact throughout the valid window, since the
        // template never wraps there. Pad to a fast FFT size for the frame only.
        let width = fft_length(frame.width);
        let height = fft_length(frame.height);
        let bins = width / 2 + 1;
        let (forward_row, inverse_row) = REAL_PLANS.with_borrow_mut(|planner| {
            (
                planner.plan_fft_forward(width),
                planner.plan_fft_inverse(width),
            )
        });
        let (forward_col, inverse_col) = COMPLEX_PLANS.with_borrow_mut(|planner| {
            (
                planner.plan_fft_forward(height),
                planner.plan_fft_inverse(height),
            )
        });
        let scratch_len = forward_row
            .get_scratch_len()
            .max(inverse_row.get_scratch_len())
            .max(forward_col.get_inplace_scratch_len())
            .max(inverse_col.get_inplace_scratch_len());
        let mut work = Self {
            width,
            height,
            bins,
            forward_row,
            inverse_row,
            forward_col,
            inverse_col,
            scratch: vec![Complex32::default(); scratch_len],
            frame_spectrum: Vec::new(),
            columns: vec![Complex32::default(); bins * height],
            rows: vec![Complex32::default(); bins * height],
            signal: vec![0.0; width],
        };
        work.forward(frame, 128.0);
        work.frame_spectrum.clone_from(&work.columns);
        work
    }

    fn forward(&mut self, image: GrayView<'_>, average: f32) {
        for y in 0..image.height {
            for (output, &pixel) in self.signal.iter_mut().zip(image.row(y)) {
                *output = f32::from(pixel) - average;
            }
            self.signal[image.width..].fill(0.0);
            let row = &mut self.rows[y * self.bins..(y + 1) * self.bins];
            self.forward_row
                .process_with_scratch(&mut self.signal, row, &mut self.scratch)
                .expect("row buffers match the FFT plan");
        }
        self.rows[image.height * self.bins..].fill(Complex32::default());
        transpose(&self.rows, &mut self.columns, self.bins, self.height);
        self.forward_col
            .process_with_scratch(&mut self.columns, &mut self.scratch);
    }

    fn correlate(&mut self, template: GrayView<'_>, average: f64) {
        self.forward(template, average as f32);
        let normalization = 1.0 / (self.width * self.height) as f32;
        for (output, &frame) in self.columns.iter_mut().zip(&self.frame_spectrum) {
            *output = (frame * output.conj()) * normalization;
        }
        self.inverse_col
            .process_with_scratch(&mut self.columns, &mut self.scratch);
        transpose(&self.columns, &mut self.rows, self.height, self.bins);
    }

    fn next_row(&mut self, y: usize) -> &[f32] {
        let row = &mut self.rows[y * self.bins..(y + 1) * self.bins];
        row[0].im = 0.0;
        row[self.bins - 1].im = 0.0;
        self.inverse_row
            .process_with_scratch(row, &mut self.signal, &mut self.scratch)
            .expect("row buffers match the inverse FFT plan");
        &self.signal
    }
}

fn transpose(source: &[Complex32], output: &mut [Complex32], width: usize, height: usize) {
    const TILE: usize = 16;
    for y0 in (0..height).step_by(TILE) {
        for x0 in (0..width).step_by(TILE) {
            for y in y0..(y0 + TILE).min(height) {
                for x in x0..(x0 + TILE).min(width) {
                    output[x * height + y] = source[y * width + x];
                }
            }
        }
    }
}
