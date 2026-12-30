use pyo3::buffer::PyBuffer;
use pyo3::exceptions::PyValueError;
use pyo3::prelude::*;
use pyo3::types::PyBytes;

use crate::template_match::{GrayImage, GrayView};

struct BgrImage {
    data: Vec<u8>,
    width: usize,
    height: usize,
}

impl BgrImage {
    fn from_python(py: Python<'_>, image: &Bound<'_, PyAny>) -> PyResult<Self> {
        let buffer = PyBuffer::<u8>::get(image)?;
        let &[height, width, 3] = buffer.shape() else {
            return Err(PyValueError::new_err(
                "Expected a 3-channel BGR uint8 image",
            ));
        };
        Ok(Self {
            data: buffer.to_vec(py)?,
            width,
            height,
        })
    }
}

fn in_range(pixel: &[u8], lower: [u8; 3], upper: [u8; 3]) -> bool {
    (0..3).all(|channel| (lower[channel]..=upper[channel]).contains(&pixel[channel]))
}

#[pyfunction]
pub fn color_row_counts(
    py: Python<'_>,
    image: &Bound<'_, PyAny>,
    lower: [u8; 3],
    upper: [u8; 3],
) -> PyResult<Vec<usize>> {
    let image = BgrImage::from_python(py, image)?;
    if image.width == 0 {
        return Ok(vec![0; image.height]);
    }
    Ok(py.detach(|| {
        image
            .data
            .chunks_exact(image.width * 3)
            .map(|row| {
                row.chunks_exact(3)
                    .filter(|pixel| in_range(pixel, lower, upper))
                    .count()
            })
            .collect()
    }))
}

fn hsv(pixel: &[u8]) -> [u8; 3] {
    let (blue, green, red) = (
        i32::from(pixel[0]),
        i32::from(pixel[1]),
        i32::from(pixel[2]),
    );
    let value = red.max(green).max(blue);
    let delta = value - red.min(green).min(blue);
    if delta == 0 {
        return [0, 0, value as u8];
    }
    // Match 8-bit OpenCV HSV quantization. Hue wraps over 180 steps.
    const SHIFT: i32 = 12;
    const HALF: i32 = 1 << (SHIFT - 1);
    let saturation_divisor = ((255 << SHIFT) + value / 2) / value;
    let hue_divisor = ((180 << SHIFT) + 3 * delta) / (6 * delta);
    let sector = if value == red {
        green - blue
    } else if value == green {
        blue - red + 2 * delta
    } else {
        red - green + 4 * delta
    };
    let hue = ((sector * hue_divisor + HALF) >> SHIFT).rem_euclid(180);
    let saturation = (delta * saturation_divisor + HALF) >> SHIFT;
    [hue as u8, saturation as u8, value as u8]
}

type Component = (usize, usize, usize, f64, f64);

#[pyfunction]
pub fn hsv_components(
    py: Python<'_>,
    image: &Bound<'_, PyAny>,
    lower: [u8; 3],
    upper: [u8; 3],
) -> PyResult<Vec<Component>> {
    let image = BgrImage::from_python(py, image)?;
    Ok(py.detach(|| {
        let mask = image
            .data
            .chunks_exact(3)
            .map(|pixel| in_range(&hsv(pixel), lower, upper))
            .collect();
        connected_components(mask, image.width, image.height)
    }))
}

fn connected_components(mut mask: Vec<bool>, width: usize, height: usize) -> Vec<Component> {
    let mut components = Vec::new();
    let mut pending = Vec::new();
    for start in 0..mask.len() {
        if !std::mem::take(&mut mask[start]) {
            continue;
        }
        pending.push(start);
        let (mut left, mut top) = (start % width, start / width);
        let (mut right, mut bottom) = (left, top);
        let (mut area, mut sum_x, mut sum_y) = (0, 0, 0);
        while let Some(index) = pending.pop() {
            let (x, y) = (index % width, index / width);
            left = left.min(x);
            right = right.max(x);
            top = top.min(y);
            bottom = bottom.max(y);
            area += 1;
            sum_x += x;
            sum_y += y;
            for ny in y.saturating_sub(1)..=(y + 1).min(height - 1) {
                for nx in x.saturating_sub(1)..=(x + 1).min(width - 1) {
                    let neighbor = ny * width + nx;
                    if std::mem::take(&mut mask[neighbor]) {
                        pending.push(neighbor);
                    }
                }
            }
        }
        components.push((
            right - left + 1,
            bottom - top + 1,
            area,
            sum_x as f64 / area as f64,
            sum_y as f64 / area as f64,
        ));
    }
    components
}

fn neighbors(index: usize, len: usize) -> (usize, usize) {
    // Reflect across the border without repeating the border pixel.
    let before = if index == 0 {
        1.min(len - 1)
    } else {
        index - 1
    };
    let after = if index + 1 == len {
        index.saturating_sub(1)
    } else {
        index + 1
    };
    (before, after)
}

fn edge_magnitude(gray: GrayView<'_>) -> Vec<u8> {
    let (width, height) = (gray.width, gray.height);
    let mut horizontal = vec![0; width * height];
    let mut blurred = vec![0; width * height];
    let mut edges = vec![0; width * height];
    // Fixed-point Gaussian kernel for a 3x3 filter with sigma 0.65.
    let gaussian = |a, b, c| 49 * a + 158 * b + 49 * c;
    for y in 0..height {
        let row = gray.row(y);
        for x in 0..width {
            let (left, right) = neighbors(x, width);
            horizontal[y * width + x] = gaussian(
                i32::from(row[left]),
                i32::from(row[x]),
                i32::from(row[right]),
            );
        }
    }
    for y in 0..height {
        let (above, below) = neighbors(y, height);
        for x in 0..width {
            let value = gaussian(
                horizontal[above * width + x],
                horizontal[y * width + x],
                horizontal[below * width + x],
            );
            blurred[y * width + x] = (value + (1 << 15)) >> 16;
        }
    }
    for y in 0..height {
        let (above, below) = neighbors(y, height);
        let top = &blurred[above * width..][..width];
        let middle = &blurred[y * width..][..width];
        let bottom = &blurred[below * width..][..width];
        for x in 0..width {
            let (left, right) = neighbors(x, width);
            let dx = top[right] - top[left] + 2 * (middle[right] - middle[left]) + bottom[right]
                - bottom[left];
            let dy =
                bottom[left] + 2 * bottom[x] + bottom[right] - top[left] - 2 * top[x] - top[right];
            let magnitude = ((dx * dx + dy * dy) as f32).sqrt() * 0.25;
            edges[y * width + x] = magnitude.round_ties_even().min(255.0) as u8;
        }
    }
    edges
}

#[pyfunction]
pub fn close_edges<'py>(
    py: Python<'py>,
    image: &Bound<'_, PyAny>,
) -> PyResult<Bound<'py, PyBytes>> {
    let image = GrayImage::from_python(py, image)?;
    let edges = py.detach(|| edge_magnitude(image.view()));
    Ok(PyBytes::new(py, &edges))
}
