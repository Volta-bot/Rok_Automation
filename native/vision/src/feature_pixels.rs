use pyo3::buffer::PyBuffer;
use pyo3::exceptions::PyValueError;
use pyo3::prelude::*;
use pyo3::types::PyBytes;

use crate::screen_pixels::BgrImage;
use crate::template_match::GrayImage;

type Point = (i32, i32);
type Vector = (f32, f32);
type Contour = (i32, i32, i32, i32, f64);

#[pyfunction]
pub fn viewport_card_shifts(
    py: Python<'_>,
    before: Vec<(String, f64)>,
    after: Vec<(String, f64)>,
    height: usize,
) -> Vec<(i32, i32)> {
    py.detach(|| {
        before
            .iter()
            .enumerate()
            .filter_map(|(before_index, (key, y))| {
                let mut best: Option<(f64, i32, i32)> = None;
                for (after_index, (after_key, after_y)) in after.iter().enumerate() {
                    if before_index % 2 != after_index % 2 || key != after_key {
                        continue;
                    }
                    let slots = before_index as i32 - after_index as i32;
                    let dy = (y - after_y).round_ties_even() as i32;
                    let error =
                        (f64::from(dy) - f64::from(slots) / 2.0 * (height as f64 * 0.188)).abs();
                    if best.is_none_or(|(previous, _, _)| error < previous) {
                        best = Some((error, slots, dy));
                    }
                }
                best.map(|(_, slots, dy)| (slots, dy))
            })
            .collect()
    })
}

#[pyfunction]
pub fn gray_feature<'py>(
    py: Python<'py>,
    image: &Bound<'_, PyAny>,
    color: bool,
    blur: bool,
) -> PyResult<Bound<'py, PyBytes>> {
    let (width, height, gray): (_, _, Vec<u8>) = if color {
        let image = BgrImage::from_python(py, image)?;
        let gray = py.detach(|| {
            image
                .data
                .chunks_exact(3)
                .map(|pixel| {
                    let [b, g, r] = [
                        u32::from(pixel[0]),
                        u32::from(pixel[1]),
                        u32::from(pixel[2]),
                    ];
                    ((3735 * b + 19235 * g + 9798 * r + (1 << 14)) >> 15) as u8
                })
                .collect()
        });
        (image.width, image.height, gray)
    } else {
        let image = GrayImage::from_python(py, image)?;
        let image = image.view();
        let pixels = (0..image.height)
            .flat_map(|y| image.row(y))
            .copied()
            .collect();
        (image.width, image.height, pixels)
    };
    let output = if blur {
        py.detach(|| gaussian5(&gray, width, height))
    } else {
        gray
    };
    Ok(PyBytes::new(py, &output))
}

fn gaussian5(gray: &[u8], width: usize, height: usize) -> Vec<u8> {
    fn reflection(index: i64, len: usize) -> usize {
        if len == 1 {
            return 0;
        }
        let edge = len as i64 - 1;
        let position = index.rem_euclid(2 * edge);
        position.min(2 * edge - position) as usize
    }

    const KERNEL: [u16; 5] = [1, 4, 6, 4, 1];
    let mut horizontal = vec![0; gray.len()];
    for (row, result) in gray
        .chunks(width.max(1))
        .zip(horizontal.chunks_mut(width.max(1)))
    {
        for (x, output) in result.iter_mut().enumerate() {
            *output = KERNEL
                .iter()
                .enumerate()
                .map(|(i, &weight)| {
                    weight * u16::from(row[reflection(x as i64 + i as i64 - 2, width)])
                })
                .sum::<u16>();
        }
    }
    let mut output = vec![0; gray.len()];
    for (y, row) in output.chunks_mut(width.max(1)).enumerate() {
        for (x, pixel) in row.iter_mut().enumerate() {
            let value = KERNEL
                .iter()
                .enumerate()
                .map(|(i, &weight)| {
                    weight * horizontal[reflection(y as i64 + i as i64 - 2, height) * width + x]
                })
                .sum::<u16>();
            *pixel = ((value + 128) >> 8) as u8;
        }
    }
    output
}

#[pyfunction]
pub fn external_contours(py: Python<'_>, mask: &Bound<'_, PyAny>) -> PyResult<Vec<Contour>> {
    let mask = GrayImage::from_python(py, mask)?;
    Ok(py.detach(|| {
        let mask = mask.view();
        let (width, height) = (mask.width, mask.height);
        if width == 0 || height == 0 {
            return Vec::new();
        }
        // A padded border joins all pixels of the exterior background.
        let stride = width + 2;
        let mut pixels = vec![0u8; stride * (height + 2)];
        for y in 0..height {
            let offset = stride * (y + 1) + 1;
            for (out, &pixel) in pixels[offset..offset + width].iter_mut().zip(mask.row(y)) {
                *out = u8::from(pixel != 0);
            }
        }
        let mut pending = vec![0];
        pixels[0] = 2;
        while let Some(index) = pending.pop() {
            let (x, y) = (index % stride, index / stride);
            let neighbors = [
                (x > 0).then(|| index - 1),
                (x <= width).then(|| index + 1),
                (y > 0).then(|| index - stride),
                (y <= height).then(|| index + stride),
            ];
            for next in neighbors.into_iter().flatten() {
                if pixels[next] == 0 {
                    pixels[next] = 2;
                    pending.push(next);
                }
            }
        }
        let mut contours = Vec::new();
        for y in 1..=height {
            for x in 1..=width {
                let index = y * stride + x;
                if pixels[index] == 1 && pixels[index - 1] == 2 {
                    contours.push(trace_contour(&mut pixels, stride, (x as i32, y as i32)));
                }
            }
        }
        contours.reverse();
        contours
    }))
}

fn trace_contour(pixels: &mut [u8], stride: usize, start: Point) -> Contour {
    const OFFSETS: [Point; 8] = [
        (-1, 0),
        (-1, -1),
        (0, -1),
        (1, -1),
        (1, 0),
        (1, 1),
        (0, 1),
        (-1, 1),
    ];
    let index = |(x, y): Point| y as usize * stride + x as usize;
    let mut current = start;
    let mut search = 0;
    let mut first_next = None;
    let (mut left, mut top) = start;
    let (mut right, mut bottom) = start;
    let mut signed_area = 0i64;
    for _ in 0..pixels.len().saturating_mul(8) {
        pixels[index(current)] = 3;
        let (x, y) = current;
        left = left.min(x);
        right = right.max(x);
        top = top.min(y);
        bottom = bottom.max(y);
        let neighbor = (search..search + 8).find_map(|direction| {
            let direction = direction % 8;
            let (dx, dy) = OFFSETS[direction];
            let point = (x + dx, y + dy);
            matches!(pixels[index(point)], 1 | 3).then_some((point, direction))
        });
        let Some((next, direction)) = neighbor else {
            break;
        };
        if current == start {
            if first_next == Some(next) {
                break;
            }
            first_next.get_or_insert(next);
        }
        signed_area += i64::from(x) * i64::from(next.1) - i64::from(y) * i64::from(next.0);
        let previous = OFFSETS[(direction + 7) % 8];
        let relative = (x + previous.0 - next.0, y + previous.1 - next.1);
        search = OFFSETS
            .iter()
            .position(|&offset| offset == relative)
            .expect("neighboring contour cells");
        current = next;
    }
    (
        left - 1,
        top - 1,
        right - left + 1,
        bottom - top + 1,
        signed_area.unsigned_abs() as f64 / 2.0,
    )
}

fn sub(a: Vector, b: Vector) -> Vector {
    (a.0 - b.0, a.1 - b.1)
}

fn dot(a: Vector, b: Vector) -> f32 {
    a.0 * b.0 + a.1 * b.1
}

fn norm(vector: Vector) -> f32 {
    dot(vector, vector).sqrt()
}

fn along(start: Vector, delta: Vector, step: f32) -> Vector {
    (start.0 + delta.0 * step, start.1 + delta.1 * step)
}

#[pyfunction]
pub fn route_score(
    py: Python<'_>,
    target: Vector,
    markers: Vec<(f32, f32, usize)>,
    dots: Vec<Vector>,
    lines: Vec<(f32, f32, f32, f32)>,
    min_dimension: f32,
    min_line_length: f32,
    min_marker_area: usize,
) -> f64 {
    py.detach(|| {
        let max_target_distance = min_dimension * 0.24;
        let max_marker_gap = min_dimension * 0.04;
        let max_line_offset = min_dimension * 0.06;
        let max_dot_offset = (min_dimension * 0.012).max(3.0);
        let mut best = 0.0f64;
        for (mx, my, area) in markers {
            let marker = (mx, my);
            let target_vector = sub(target, marker);
            let target_distance = norm(target_vector);
            if !(min_dimension * 0.025..=max_target_distance).contains(&target_distance) {
                continue;
            }
            for &(x1, y1, x2, y2) in &lines {
                let (first, second) = ((x1, y1), (x2, y2));
                let gap_first = norm(sub(first, marker));
                let gap_second = norm(sub(second, marker));
                let (gap, far) = if gap_first <= gap_second {
                    (gap_first, second)
                } else {
                    (gap_second, first)
                };
                if gap > max_marker_gap {
                    continue;
                }
                let trail = sub(far, marker);
                let trail_length = norm(trail);
                if trail_length < min_line_length {
                    continue;
                }
                let cosine = f64::from(dot(target_vector, trail))
                    / (f64::from(target_distance) * f64::from(trail_length));
                if cosine > -0.72 {
                    continue;
                }
                let line = sub(second, first);
                let length_squared = dot(line, line);
                if length_squared == 0.0 {
                    continue;
                }
                let projection = dot(sub(target, first), line) / length_squared;
                if !(-0.20..=1.20).contains(&projection) {
                    continue;
                }
                let offset = norm(sub(target, along(first, line, projection)));
                if offset > max_line_offset {
                    continue;
                }
                let trail_squared = dot(trail, trail);
                let (mut first_dot, mut last_dot, mut count) =
                    (f32::INFINITY, f32::NEG_INFINITY, 0);
                for &point in &dots {
                    let relative = sub(point, marker);
                    let distance = dot(relative, trail) / trail_squared;
                    if (-0.05..=1.15).contains(&distance)
                        && norm(relative) > max_marker_gap
                        && norm(sub(point, along(marker, trail, distance))) <= max_dot_offset
                    {
                        first_dot = first_dot.min(distance);
                        last_dot = last_dot.max(distance);
                        count += 1;
                    }
                }
                if count < 3 || last_dot - first_dot < 0.12 {
                    continue;
                }
                let angle_score = ((-cosine - 0.72) / 0.28).clamp(0.0, 1.0);
                let offset_score = (1.0 - f64::from(offset) / f64::from(max_line_offset)).max(0.0);
                let area_score = (area as f64 / (min_marker_area * 2).max(1) as f64).min(1.0);
                let dot_score = (f64::from(count) / 6.0).min(1.0);
                best = best.max(
                    0.48 * angle_score + 0.32 * offset_score + 0.08 * area_score + 0.12 * dot_score,
                );
            }
        }
        best
    })
}

fn line_ray(origin: Point, direction: (f32, f32), sign: i32) -> impl Iterator<Item = Point> {
    const SHIFT: i32 = 16;
    let (dx, dy) = direction;
    let x_major = dx.abs() > dy.abs();
    let scaled = (1 << SHIFT) as f32;
    let (major, minor, step_major, step_minor) = if x_major {
        (
            origin.0,
            origin.1,
            dx.signum() as i32,
            (dy * scaled / dx.abs()).round_ties_even() as i32,
        )
    } else {
        (
            origin.1,
            origin.0,
            dy.signum() as i32,
            (dx * scaled / dy.abs()).round_ties_even() as i32,
        )
    };
    let mut major = major;
    let mut minor = (i64::from(minor) << SHIFT) + (1 << (SHIFT - 1));
    std::iter::from_fn(move || {
        let cell = (minor >> SHIFT) as i32;
        let point = if x_major {
            (major, cell)
        } else {
            (cell, major)
        };
        major += sign * step_major;
        minor += i64::from(sign * step_minor);
        Some(point)
    })
}

#[pyfunction]
pub fn line_segments(
    py: Python<'_>,
    mask: &Bound<'_, PyAny>,
    threshold: i32,
    min_length: i32,
    max_gap: usize,
) -> PyResult<Vec<(i32, i32, i32, i32)>> {
    let mask = GrayImage::from_python(py, mask)?;
    Ok(py.detach(|| {
        let mask = mask.view();
        let (width, height) = (mask.width, mask.height);
        let mut pixels: Vec<_> = (0..height)
            .flat_map(|y| mask.row(y))
            .map(|&pixel| pixel != 0)
            .collect();
        let mut points: Vec<_> = pixels
            .iter()
            .enumerate()
            .filter_map(|(i, &pixel)| pixel.then(|| ((i % width) as i32, (i / width) as i32)))
            .collect();
        if points.len() < threshold.max(1) as usize {
            return Vec::new();
        }
        // Use the reference angle grid and sample order so the same trail wins
        // when more than one line crosses the same bright pixels.
        let step = f64::from(std::f32::consts::PI / 180.0);
        let angles: Vec<_> = (0..180)
            .map(|n| {
                let (sin, cos) = (f64::from(n) * step).sin_cos();
                (cos as f32, sin as f32)
            })
            .collect();
        let max_rho = width + height;
        let bins = 2 * max_rho + 1;
        let mut accumulator = vec![0; angles.len() * bins];
        let votes = |(x, y): Point| {
            angles.iter().enumerate().map(move |(angle, &(cos, sin))| {
                let rho = (x as f32 * cos + y as f32 * sin).round_ties_even() as isize;
                (angle, angle * bins + (rho + max_rho as isize) as usize)
            })
        };
        let inside = |&(x, y): &Point| x >= 0 && y >= 0 && x < width as i32 && y < height as i32;
        let index = |(x, y): Point| y as usize * width + x as usize;
        let mut state = u64::MAX;
        let mut segments = Vec::new();
        while !points.is_empty() {
            state = u64::from(state as u32) * 4_164_903_690 + (state >> 32);
            let start = points.swap_remove(state as u32 as usize % points.len());
            if !pixels[index(start)] {
                continue;
            }
            let (mut best, mut axis) = (threshold - 1, 0);
            for (angle, bin) in votes(start) {
                accumulator[bin] += 1;
                if accumulator[bin] > best {
                    best = accumulator[bin];
                    axis = angle;
                }
            }
            if best < threshold {
                continue;
            }
            let (cos, sin) = angles[axis];
            let direction = (-sin, cos);
            let ends = [1, -1].map(|sign| {
                let mut end = start;
                let mut gap = 0;
                for point in line_ray(start, direction, sign).take_while(inside) {
                    if pixels[index(point)] {
                        end = point;
                        gap = 0;
                    } else {
                        gap += 1;
                        if gap > max_gap {
                            break;
                        }
                    }
                }
                end
            });
            let [(x1, y1), (x2, y2)] = ends;
            let keep = (x2 - x1).abs().max((y2 - y1).abs()) >= min_length;
            for (sign, end) in [1, -1].into_iter().zip(ends) {
                for point in line_ray(start, direction, sign) {
                    if std::mem::take(&mut pixels[index(point)]) && keep {
                        for (_, bin) in votes(point) {
                            accumulator[bin] -= 1;
                        }
                    }
                    if point == end {
                        break;
                    }
                }
            }
            if keep {
                segments.push((x1, y1, x2, y2));
            }
        }
        segments
    }))
}

#[pyfunction]
pub fn pixel_difference(
    py: Python<'_>,
    before: &Bound<'_, PyAny>,
    after: &Bound<'_, PyAny>,
    threshold: u8,
) -> PyResult<(f64, f64)> {
    let before = PyBuffer::<u8>::get(before)?;
    let after = PyBuffer::<u8>::get(after)?;
    if before.shape() != after.shape() {
        return Err(PyValueError::new_err(
            "Pixel comparisons require equal shapes",
        ));
    }
    let before = before.to_vec(py)?;
    let after = after.to_vec(py)?;
    Ok(py.detach(|| {
        let count = before.len();
        if count == 0 {
            return (0.0, 0.0);
        }
        let (mut total, mut changed) = (0u64, 0usize);
        for (a, b) in before.into_iter().zip(after) {
            let difference = a.abs_diff(b);
            total += u64::from(difference);
            changed += usize::from(difference > threshold);
        }
        (total as f64 / count as f64, changed as f64 / count as f64)
    }))
}

#[pyfunction]
pub fn close_mask<'py>(
    py: Python<'py>,
    mask: &Bound<'_, PyAny>,
    size: usize,
) -> PyResult<Bound<'py, PyBytes>> {
    let mask = GrayImage::from_python(py, mask)?;
    if size == 0 || size % 2 == 0 {
        return Err(PyValueError::new_err(
            "Closing requires a positive odd kernel size",
        ));
    }
    let closed = py.detach(|| {
        let mask = mask.view();
        let (w, h) = (mask.width, mask.height);
        let radius = (size / 2) as i64;
        let spans: Vec<_> = (-radius..=radius)
            .map(|y| {
                let span = ((radius * radius - y * y) as f64).sqrt().round_ties_even() as usize;
                (y, span)
            })
            .collect();
        let mut dilated = vec![0; w * h];
        for y in 0..h {
            for (x, &pixel) in mask.row(y).iter().enumerate() {
                if pixel == 0 {
                    continue;
                }
                for &(dy, span) in &spans {
                    let row = y as i64 + dy;
                    if (0..h as i64).contains(&row) {
                        let start = row as usize * w;
                        dilated[start + x.saturating_sub(span)..start + (x + span + 1).min(w)]
                            .fill(255);
                    }
                }
            }
        }
        let mut closed = vec![0; w * h];
        for (index, &pixel) in dilated.iter().enumerate() {
            if pixel == 0 {
                continue;
            }
            let (x, y) = (index % w, index / w);
            if spans.iter().all(|&(dy, span)| {
                let row = y as i64 + dy;
                if !(0..h as i64).contains(&row) {
                    return true;
                }
                let start = row as usize * w;
                !dilated[start + x.saturating_sub(span)..start + (x + span + 1).min(w)].contains(&0)
            }) {
                closed[index] = 255;
            }
        }
        closed
    });
    Ok(PyBytes::new(py, &closed))
}
