use std::io::Cursor;

use pyo3::buffer::PyBuffer;
use pyo3::exceptions::{PyOSError, PyValueError};
use pyo3::prelude::*;
use pyo3::types::{PyByteArray, PyBytes};

struct Pixels {
    width: usize,
    height: usize,
    channels: usize,
    data: Vec<u8>,
}

impl Pixels {
    fn from_buffer(py: Python<'_>, image: &Bound<'_, PyAny>) -> PyResult<Self> {
        let buffer = PyBuffer::<u8>::get(image)?;
        let (height, width, channels) = match buffer.shape() {
            &[height, width] => (height, width, 1),
            &[height, width, channels @ (1 | 3 | 4)] => (height, width, channels),
            _ => {
                return Err(PyValueError::new_err(
                    "Expected a grayscale, BGR or BGRA uint8 frame",
                ))
            }
        };
        if width == 0 || height == 0 {
            return Err(PyValueError::new_err("Expected a nonempty frame"));
        }
        let contiguous_columns = match buffer.strides() {
            &[_, 1] => true,
            &[_, col, 1] => col == channels as isize,
            _ => false,
        };
        let data =
            if !buffer.is_c_contiguous() && contiguous_columns && buffer.suboffsets().is_none() {
                let mut data = vec![0; buffer.len_bytes()];
                for (y, row) in data.chunks_exact_mut(width * channels).enumerate() {
                    let indices = [y, 0, 0];
                    // A pinned buffer with contiguous columns exposes each complete logical row.
                    unsafe {
                        std::ptr::copy_nonoverlapping(
                            buffer.get_ptr(&indices[..buffer.dimensions()]).cast::<u8>(),
                            row.as_mut_ptr(),
                            row.len(),
                        );
                    }
                }
                data
            } else {
                buffer.to_vec(py)?
            };
        Ok(Self {
            width,
            height,
            channels,
            data,
        })
    }
}

fn gray_sum(r: u32, g: u32, b: u32) -> u32 {
    9797 * r + 19234 * g + 3737 * b
}

fn gamma_table(exponent: f64) -> [u8; 256] {
    std::array::from_fn(|index| ((index as f64 / 255.0).powf(exponent) * 255.0).round() as u8)
}

fn read_png(data: &[u8], grayscale: bool) -> Result<Option<Pixels>, png::DecodingError> {
    let mut decoder = png::Decoder::new(Cursor::new(data));
    decoder.set_transformations(if grayscale {
        png::Transformations::EXPAND
    } else {
        png::Transformations::normalize_to_color8()
    });
    let mut reader = decoder.read_info()?;
    let header = reader.info();
    let gamma = header
        .srgb
        .map(|_| png::ScaledFloat::from_scaled(45_455))
        .or(header.gama_chunk)
        .map(|value| f64::from(value.into_scaled()) / 100_000.0)
        .filter(|value| *value > 0.0 && (*value - 1.0).abs() > 0.05);
    // Preserve rotation and animation handling in the compatibility decoder.
    if header.exif_metadata.is_some()
        || header.animation_control.is_some()
        || (grayscale
            && header.bit_depth == png::BitDepth::Sixteen
            && gamma.is_some()
            && header.color_type.samples() >= 3)
    {
        return Ok(None);
    }
    let mut decoded = vec![
        0;
        reader
            .output_buffer_size()
            .ok_or(png::DecodingError::LimitsExceeded)?
    ];
    let info = reader.next_frame(&mut decoded)?;
    reader.finish()?;
    if reader.info().exif_metadata.is_some() {
        return Ok(None);
    }
    decoded.truncate(info.buffer_size());
    let source_channels = info.color_type.samples();
    let width = info.width as usize;
    let height = info.height as usize;
    let data = if info.bit_depth == png::BitDepth::Sixteen {
        decoded
            .chunks_exact(source_channels * 2)
            .map(|pixel| {
                if source_channels < 3 {
                    pixel[0]
                } else {
                    let read =
                        |index| u32::from(u16::from_be_bytes([pixel[index], pixel[index + 1]]));
                    ((gray_sum(read(0), read(2), read(4)) + 16384) >> 23) as u8
                }
            })
            .collect()
    } else {
        match (grayscale, source_channels) {
            (true, 1) => decoded,
            (true, 2) => decoded.chunks_exact(2).map(|pixel| pixel[0]).collect(),
            (true, _) => {
                let correction = gamma.map(|gamma| (gamma_table(1.0 / gamma), gamma_table(gamma)));
                decoded
                    .chunks_exact(source_channels)
                    .map(|p| {
                        let (r, g, b) = (p[0], p[1], p[2]);
                        if let Some((linear, encoded)) = &correction {
                            if r == g && g == b {
                                return r;
                            }
                            let lookup = |value: u8| u32::from(linear[value as usize]);
                            encoded[((gray_sum(lookup(r), lookup(g), lookup(b)) + 16384) >> 15)
                                as usize]
                        } else {
                            (gray_sum(u32::from(r), u32::from(g), u32::from(b)) >> 15) as u8
                        }
                    })
                    .collect()
            }
            (false, 1 | 2) => decoded
                .chunks_exact(source_channels)
                .flat_map(|p| [p[0]; 3])
                .collect(),
            (false, 3) => {
                for pixel in decoded.chunks_exact_mut(3) {
                    pixel.swap(0, 2);
                }
                decoded
            }
            (false, _) => decoded
                .chunks_exact(source_channels)
                .flat_map(|p| [p[2], p[1], p[0]])
                .collect(),
        }
    };
    Ok(Some(Pixels {
        width,
        height,
        channels: if grayscale { 1 } else { 3 },
        data,
    }))
}

type DecodedFrame<'py> = (Bound<'py, PyByteArray>, usize, usize);

#[pyfunction]
pub fn decode_png<'py>(
    py: Python<'py>,
    data: &Bound<'_, PyBytes>,
    grayscale: bool,
) -> PyResult<Option<DecodedFrame<'py>>> {
    let data = data.as_bytes();
    let frame = py
        .detach(|| read_png(data, grayscale))
        .map_err(|error| PyValueError::new_err(error.to_string()))?;
    Ok(frame.map(|frame| (PyByteArray::new(py, &frame.data), frame.width, frame.height)))
}

fn write_png(mut frame: Pixels) -> Result<Vec<u8>, png::EncodingError> {
    let mut output = Vec::new();
    if frame.channels > 1 {
        for pixel in frame.data.chunks_exact_mut(frame.channels) {
            pixel.swap(0, 2);
        }
    }
    let mut encoder = png::Encoder::new(&mut output, frame.width as u32, frame.height as u32);
    encoder.set_color(match frame.channels {
        1 => png::ColorType::Grayscale,
        3 => png::ColorType::Rgb,
        _ => png::ColorType::Rgba,
    });
    encoder.set_depth(png::BitDepth::Eight);
    encoder.set_compression(png::Compression::Fast);
    let mut writer = encoder.write_header()?;
    writer.write_image_data(&frame.data)?;
    writer.finish()?;
    Ok(output)
}

#[pyfunction]
pub fn encode_png<'py>(py: Python<'py>, image: &Bound<'_, PyAny>) -> PyResult<Bound<'py, PyBytes>> {
    let frame = Pixels::from_buffer(py, image)?;
    let encoded = py
        .detach(|| write_png(frame))
        .map_err(|error| PyOSError::new_err(error.to_string()))?;
    Ok(PyBytes::new(py, &encoded))
}

pub(crate) fn live_gray(b: u8, g: u8, r: u8) -> u8 {
    ((3735 * u32::from(b) + 19235 * u32::from(g) + 9798 * u32::from(r) + (1 << 14)) >> 15) as u8
}

#[pyfunction]
pub fn capture_gray<'py>(
    py: Python<'py>,
    image: &Bound<'_, PyAny>,
) -> PyResult<Bound<'py, PyByteArray>> {
    let buffer = PyBuffer::<u8>::get(image)?;
    let &[height, width, 3] = buffer.shape() else {
        return Err(PyValueError::new_err("Expected a BGR uint8 frame"));
    };
    if let Some(input) = buffer.as_slice(py) {
        return PyByteArray::new_with(py, width * height, |output| {
            for (out, pixel) in output.iter_mut().zip(input.chunks_exact(3)) {
                *out = live_gray(pixel[0].get(), pixel[1].get(), pixel[2].get());
            }
            Ok(())
        });
    }
    let frame = Pixels::from_buffer(py, image)?;
    PyByteArray::new_with(py, width * height, |output| {
        for (out, pixel) in output.iter_mut().zip(frame.data.chunks_exact(3)) {
            *out = live_gray(pixel[0], pixel[1], pixel[2]);
        }
        Ok(())
    })
}

#[pyfunction]
pub fn flip_renderer_frame<'py>(
    py: Python<'py>,
    image: &Bound<'_, PyAny>,
) -> PyResult<Bound<'py, PyByteArray>> {
    let buffer = PyBuffer::<u8>::get(image)?;
    let &[height, width, 4] = buffer.shape() else {
        return Err(PyValueError::new_err("Expected a MuMu RGBA renderer frame"));
    };
    let input = buffer
        .as_slice(py)
        .ok_or_else(|| PyValueError::new_err("Expected a contiguous MuMu renderer frame"))?;
    if width == 0 || height == 0 {
        return Err(PyValueError::new_err(
            "Expected a nonempty MuMu renderer frame",
        ));
    }
    PyByteArray::new_with(py, width * height * 3, |output| {
        for (out, source) in output
            .chunks_exact_mut(width * 3)
            .zip(input.chunks_exact(width * 4).rev())
        {
            for (pixel, rgba) in out.chunks_exact_mut(3).zip(source.chunks_exact(4)) {
                pixel.copy_from_slice(&[rgba[2].get(), rgba[1].get(), rgba[0].get()]);
            }
        }
        Ok(())
    })
}

#[pyfunction]
pub fn capture_crop(
    width: i64,
    height: i64,
    target_width: usize,
    target_height: usize,
    tolerance: f64,
) -> (i64, i64, i64, i64) {
    if width <= 0 || height <= 0 || target_width == 0 || target_height == 0 {
        return (0, 0, width.max(0), height.max(0));
    }
    let aspect = width as f64 / height as f64;
    let target = target_width as f64 / target_height as f64;
    if (aspect - target).abs() <= tolerance {
        (0, 0, width, height)
    } else if aspect > target {
        let cropped = (height as f64 * target).round_ties_even().max(1.0) as i64;
        ((width - cropped) / 2, 0, cropped, height)
    } else {
        let cropped = (width as f64 / target).round_ties_even().max(1.0) as i64;
        (0, (height - cropped) / 2, width, cropped)
    }
}

type Span = (usize, Vec<f32>);

fn area_spans(source: usize, target: usize) -> Vec<Span> {
    let scale = source as f64 / target as f64;
    (0..target)
        .map(|out| {
            let start = out as f64 * scale;
            let end = ((out + 1) as f64 * scale).min(source as f64);
            let first = start.floor() as usize;
            let last = end.ceil() as usize;
            let weights = (first..last)
                .map(|sample| {
                    (((sample + 1) as f64).min(end) - (sample as f64).max(start)) as f32
                        / scale as f32
                })
                .collect();
            (first, weights)
        })
        .collect()
}

fn resize_area(frame: &Pixels, width: usize, height: usize, output: &mut [u8]) {
    let columns = area_spans(frame.width, width);
    let stride = width * frame.channels;
    let source_stride = frame.width * frame.channels;
    let mut horizontal = vec![0.0; stride];
    let mut blended = vec![0.0; stride];
    let mut cached_row = usize::MAX;
    for ((start, weights), row) in area_spans(frame.height, height)
        .into_iter()
        .zip(output.chunks_exact_mut(stride))
    {
        blended.fill(0.0);
        for (source_y, weight) in (start..).zip(weights) {
            if source_y != cached_row {
                let source = &frame.data[source_y * source_stride..][..source_stride];
                for (target, (x, weights)) in
                    horizontal.chunks_exact_mut(frame.channels).zip(&columns)
                {
                    target.fill(0.0);
                    let offset = x * frame.channels;
                    for (p, &wx) in source[offset..].chunks_exact(frame.channels).zip(weights) {
                        for (sum, &channel) in target.iter_mut().zip(p) {
                            *sum += f32::from(channel) * wx;
                        }
                    }
                }
                cached_row = source_y;
            }
            for (sum, &value) in blended.iter_mut().zip(&horizontal) {
                *sum += value * weight;
            }
        }
        for (pixel, &value) in row.iter_mut().zip(&blended) {
            *pixel = value.round_ties_even() as u8;
        }
    }
}

fn integer_area(frame: &Pixels, width: usize, height: usize, output: &mut [u8]) {
    let (sx, sy) = (frame.width / width, frame.height / height);
    let stride = frame.width * frame.channels;
    let count = (sx * sy) as f32;
    for (y, row) in output.chunks_exact_mut(width * frame.channels).enumerate() {
        for (x, pixel) in row.chunks_exact_mut(frame.channels).enumerate() {
            for (channel, result) in pixel.iter_mut().enumerate() {
                let start = y * sy * stride + x * sx * frame.channels + channel;
                let mut sum = 0u32;
                for dy in 0..sy {
                    let offset = start + dy * stride;
                    for dx in 0..sx {
                        sum += u32::from(frame.data[offset + dx * frame.channels]);
                    }
                }
                *result = if sx == 2 && sy == 2 {
                    ((sum + 2) / 4) as u8
                } else {
                    (sum as f32 / count).round_ties_even() as u8
                };
            }
        }
    }
}

fn linear_points(source: usize, target: usize, area: bool) -> Vec<(usize, usize, u32, u32)> {
    let scale = source as f64 / target as f64;
    let inverse = target as f64 / source as f64;
    const UNIT: f32 = 2048.0;
    (0..target)
        .map(|index| {
            let (start, fraction) = if area {
                let start = (index as f64 * scale).floor();
                let offset = ((index + 1) as f64 - (start + 1.0) * inverse).max(0.0) as f32;
                (start as isize, offset.fract())
            } else {
                let position = ((index as f64 + 0.5) * scale - 0.5) as f32;
                let start = position.floor();
                (start as isize, position - start)
            };
            let a = start.clamp(0, source as isize - 1) as usize;
            let b = (start + 1).clamp(0, source as isize - 1) as usize;
            let wb = (fraction * UNIT).round_ties_even() as u32;
            (a, b, UNIT as u32 - wb, wb)
        })
        .collect()
}

fn resize_linear(frame: &Pixels, width: usize, height: usize, area: bool, output: &mut [u8]) {
    let columns = linear_points(frame.width, width, area);
    let source_stride = frame.width * frame.channels;
    for ((y0, y1, wy0, wy1), row) in linear_points(frame.height, height, area)
        .into_iter()
        .zip(output.chunks_exact_mut(width * frame.channels))
    {
        let rows = [
            &frame.data[y0 * source_stride..],
            &frame.data[y1 * source_stride..],
        ];
        for (&(x0, x1, wx0, wx1), pixel) in columns.iter().zip(row.chunks_exact_mut(frame.channels))
        {
            for (c, channel) in pixel.iter_mut().enumerate() {
                let a = x0 * frame.channels + c;
                let b = x1 * frame.channels + c;
                let upper = u32::from(rows[0][a]) * wx0 + u32::from(rows[0][b]) * wx1;
                let lower = u32::from(rows[1][a]) * wx0 + u32::from(rows[1][b]) * wx1;
                // The 8-bit reference shifts each weighted row separately.
                let top = (wy0 * (upper >> 4)) >> 16;
                let bottom = (wy1 * (lower >> 4)) >> 16;
                *channel = ((top + bottom + 2) >> 2) as u8;
            }
        }
    }
}

fn resize(frame: Pixels, width: usize, height: usize, area: bool) -> PyResult<Vec<u8>> {
    let size = width
        .checked_mul(height)
        .and_then(|n| n.checked_mul(frame.channels))
        .filter(|&size| size > 0 && size <= 268_435_456)
        .ok_or_else(|| PyValueError::new_err("Invalid capture resize dimensions"))?;
    if (frame.width, frame.height) == (width, height) {
        return Ok(frame.data);
    }
    let mut output = vec![0; size];
    if area && frame.width >= width && frame.height >= height {
        if frame.width % width == 0 && frame.height % height == 0 {
            integer_area(&frame, width, height, &mut output);
        } else {
            resize_area(&frame, width, height, &mut output);
        }
    } else {
        resize_linear(&frame, width, height, area, &mut output);
    }
    Ok(output)
}

#[pyfunction]
pub fn resize_capture<'py>(
    py: Python<'py>,
    image: &Bound<'_, PyAny>,
    width: usize,
    height: usize,
    area: bool,
) -> PyResult<Bound<'py, PyByteArray>> {
    if area && width > 0 && height > 0 && width % 2 == 0 && height % 2 == 0 {
        let buffer = PyBuffer::<u8>::get(image)?;
        if let &[source_height, source_width, 3] = buffer.shape() {
            if source_width % 3 == 0
                && source_height % 3 == 0
                && width / 2 == source_width / 3
                && height / 2 == source_height / 3
            {
                if let Some(input) = buffer.as_slice(py) {
                    let input_stride = source_width * 3;
                    let output_stride = width * 3;
                    return PyByteArray::new_with(py, output_stride * height, |output| {
                        for (input_rows, output_rows) in input
                            .chunks_exact(input_stride * 3)
                            .zip(output.chunks_exact_mut(output_stride * 2))
                        {
                            let (top, rest) = input_rows.split_at(input_stride);
                            let (middle, bottom) = rest.split_at(input_stride);
                            let (upper, lower) = output_rows.split_at_mut(output_stride);
                            for ((((top, middle), bottom), upper), lower) in top
                                .chunks_exact(9)
                                .zip(middle.chunks_exact(9))
                                .zip(bottom.chunks_exact(9))
                                .zip(upper.chunks_exact_mut(6))
                                .zip(lower.chunks_exact_mut(6))
                            {
                                let a: [u16; 9] = std::array::from_fn(|i| {
                                    2 * u16::from(top[i].get()) + u16::from(middle[i].get())
                                });
                                let b: [u16; 9] = std::array::from_fn(|i| {
                                    u16::from(middle[i].get()) + 2 * u16::from(bottom[i].get())
                                });
                                for channel in 0..3 {
                                    upper[channel] =
                                        ((2 * a[channel] + a[channel + 3] + 4) / 9) as u8;
                                    upper[channel + 3] =
                                        ((a[channel + 3] + 2 * a[channel + 6] + 4) / 9) as u8;
                                    lower[channel] =
                                        ((2 * b[channel] + b[channel + 3] + 4) / 9) as u8;
                                    lower[channel + 3] =
                                        ((b[channel + 3] + 2 * b[channel + 6] + 4) / 9) as u8;
                                }
                            }
                        }
                        Ok(())
                    });
                }
            }
        }
    }
    let frame = Pixels::from_buffer(py, image)?;
    let pixels = py.detach(|| resize(frame, width, height, area))?;
    Ok(PyByteArray::new(py, &pixels))
}

#[pyfunction]
pub fn display_difference(
    py: Python<'_>,
    first: &Bound<'_, PyAny>,
    second: &Bound<'_, PyAny>,
) -> PyResult<f64> {
    let first = Pixels::from_buffer(py, first)?;
    let second = Pixels::from_buffer(py, second)?;
    if (first.width, first.height, first.channels) != (second.width, second.height, second.channels)
    {
        return Err(PyValueError::new_err(
            "Display comparison requires matching frame dimensions",
        ));
    }
    py.detach(|| {
        let first = resize(first, 160, 90, true)?;
        let second = resize(second, 160, 90, true)?;
        let difference: u64 = first
            .iter()
            .zip(second)
            .map(|(&a, b)| u64::from(a.abs_diff(b)))
            .sum();
        Ok(difference as f64 / first.len() as f64)
    })
}

fn glyph(ascii: u8) -> [u8; 7] {
    match ascii.to_ascii_uppercase() {
        b'A' => [14, 17, 17, 31, 17, 17, 17],
        b'B' => [30, 17, 17, 30, 17, 17, 30],
        b'C' => [14, 17, 16, 16, 16, 17, 14],
        b'D' => [30, 17, 17, 17, 17, 17, 30],
        b'E' => [31, 16, 16, 30, 16, 16, 31],
        b'F' => [31, 16, 16, 30, 16, 16, 16],
        b'G' => [14, 17, 16, 23, 17, 17, 14],
        b'H' => [17, 17, 17, 31, 17, 17, 17],
        b'I' => [14, 4, 4, 4, 4, 4, 14],
        b'J' => [7, 2, 2, 2, 18, 18, 12],
        b'K' => [17, 18, 20, 24, 20, 18, 17],
        b'L' => [16, 16, 16, 16, 16, 16, 31],
        b'M' => [17, 27, 21, 21, 17, 17, 17],
        b'N' => [17, 25, 21, 19, 17, 17, 17],
        b'O' => [14, 17, 17, 17, 17, 17, 14],
        b'P' => [30, 17, 17, 30, 16, 16, 16],
        b'Q' => [14, 17, 17, 17, 21, 18, 13],
        b'R' => [30, 17, 17, 30, 20, 18, 17],
        b'S' => [15, 16, 16, 14, 1, 1, 30],
        b'T' => [31, 4, 4, 4, 4, 4, 4],
        b'U' => [17, 17, 17, 17, 17, 17, 14],
        b'V' => [17, 17, 17, 17, 17, 10, 4],
        b'W' => [17, 17, 17, 21, 21, 27, 17],
        b'X' => [17, 17, 10, 4, 10, 17, 17],
        b'Y' => [17, 17, 10, 4, 4, 4, 4],
        b'Z' => [31, 1, 2, 4, 8, 16, 31],
        b'0' => [14, 17, 19, 21, 25, 17, 14],
        b'1' => [4, 12, 4, 4, 4, 4, 14],
        b'2' => [14, 17, 1, 2, 4, 8, 31],
        b'3' => [30, 1, 1, 14, 1, 1, 30],
        b'4' => [2, 6, 10, 18, 31, 2, 2],
        b'5' => [31, 16, 16, 30, 1, 1, 30],
        b'6' => [14, 16, 16, 30, 17, 17, 14],
        b'7' => [31, 1, 2, 4, 8, 8, 8],
        b'8' => [14, 17, 17, 14, 17, 17, 14],
        b'9' => [14, 17, 17, 15, 1, 1, 14],
        b' ' => [0; 7],
        b'.' => [0, 0, 0, 0, 0, 0, 4],
        b',' => [0, 0, 0, 0, 0, 4, 8],
        b'!' => [4, 4, 4, 4, 4, 0, 4],
        b':' => [0, 0, 4, 0, 4, 0, 0],
        b';' => [0, 0, 4, 0, 4, 4, 8],
        b'-' => [0, 0, 0, 31, 0, 0, 0],
        b'_' => [0, 0, 0, 0, 0, 0, 31],
        b'+' => [0, 4, 4, 31, 4, 4, 0],
        b'=' => [0, 0, 31, 0, 31, 0, 0],
        b'\'' => [4, 4, 8, 0, 0, 0, 0],
        b'"' => [10, 10, 0, 0, 0, 0, 0],
        b'/' => [1, 1, 2, 4, 8, 16, 16],
        b'\\' => [16, 16, 8, 4, 2, 1, 1],
        b'(' => [2, 4, 8, 8, 8, 4, 2],
        b')' => [8, 4, 2, 2, 2, 4, 8],
        b'[' => [14, 8, 8, 8, 8, 8, 14],
        b']' => [14, 2, 2, 2, 2, 2, 14],
        b'<' => [1, 2, 4, 8, 4, 2, 1],
        b'>' => [16, 8, 4, 2, 4, 8, 16],
        b'#' => [10, 10, 31, 10, 31, 10, 10],
        b'%' => [25, 25, 2, 4, 8, 19, 19],
        b'@' => [14, 17, 23, 21, 23, 16, 14],
        _ => [14, 17, 1, 2, 4, 0, 4],
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn png_round_trip_preserves_bgr_order_and_reports_truncated_input() {
        let data = vec![0, 12, 255, 215, 44, 8, 31, 220, 47, 255, 0, 121];
        let encoded = write_png(Pixels {
            width: 2,
            height: 2,
            channels: 3,
            data: data.clone(),
        })
        .unwrap();
        let decoded = read_png(&encoded, false).unwrap().unwrap();
        assert_eq!((decoded.width, decoded.height, decoded.channels), (2, 2, 3));
        assert_eq!(decoded.data, data);
        assert!(read_png(&encoded[..encoded.len() / 2], false).is_err());
    }

    #[test]
    fn area_resize_uses_weighted_coverage_and_preserves_constant_channels() {
        let frame = Pixels {
            width: 3,
            height: 3,
            channels: 3,
            data: (0..3)
                .flat_map(|y| (0..3).flat_map(move |x| [30 * y + 10 * x, 127, 255]))
                .collect(),
        };
        let mut output = [0; 12];
        resize_area(&frame, 2, 2, &mut output);
        assert_eq!(
            output,
            [13, 127, 255, 27, 127, 255, 53, 127, 255, 67, 127, 255]
        );
    }

    #[test]
    fn capture_crop_centers_wide_and_tall_views() {
        assert_eq!(
            capture_crop(2560, 1080, 1280, 720, 0.02),
            (320, 0, 1920, 1080)
        );
        assert_eq!(
            capture_crop(1920, 1200, 1280, 720, 0.02),
            (0, 60, 1920, 1080)
        );
        assert_eq!(capture_crop(1278, 718, 1280, 720, 0.02), (0, 0, 1278, 718));
    }
}

#[pyfunction]
pub fn diagnostic_png<'py>(
    py: Python<'py>,
    width: usize,
    height: usize,
    lines: Vec<String>,
) -> PyResult<Bound<'py, PyBytes>> {
    let length = width
        .checked_mul(height)
        .filter(|&size| size > 0 && size <= 268_435_456)
        .ok_or_else(|| PyValueError::new_err("Invalid diagnostic frame dimensions"))?;
    let encoded = py
        .detach(|| {
            const SCALE: usize = 2;
            let mut data = vec![28; length];
            for (line, y) in lines.iter().zip((50..).step_by(38)) {
                if y + 7 * SCALE > height {
                    break;
                }
                for (character, x) in line.bytes().zip((48..).step_by(6 * SCALE)) {
                    if x + 5 * SCALE > width {
                        break;
                    }
                    for (row, bits) in glyph(character).into_iter().enumerate() {
                        for column in 0..5 {
                            if bits & (16 >> column) != 0 {
                                for dy in 0..SCALE {
                                    let offset =
                                        (y + row * SCALE + dy) * width + x + column * SCALE;
                                    data[offset..offset + SCALE].fill(235);
                                }
                            }
                        }
                    }
                }
            }
            write_png(Pixels {
                width,
                height,
                channels: 1,
                data,
            })
        })
        .map_err(|error| PyOSError::new_err(error.to_string()))?;
    Ok(PyBytes::new(py, &encoded))
}
