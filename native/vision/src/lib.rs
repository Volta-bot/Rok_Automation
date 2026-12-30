use std::ffi::{c_char, c_void, CStr};
use std::fs::File;
use std::io::Read;
use std::path::{Path, PathBuf};

use libloading::os::windows::{
    Library, LOAD_LIBRARY_SEARCH_DEFAULT_DIRS, LOAD_LIBRARY_SEARCH_DLL_LOAD_DIR,
};
use pyo3::exceptions::{PyOSError, PyRuntimeError};
use pyo3::prelude::*;

mod capture_pixels;
mod feature_pixels;
mod ocr;
mod screen_pixels;
mod template_match;

#[repr(C)]
struct OrtApiBase {
    get_api: unsafe extern "system" fn(u32) -> *const c_void,
    get_version_string: unsafe extern "system" fn() -> *const c_char,
}

fn runtime_version(path: &Path) -> PyResult<String> {
    let fail = |error: &dyn std::fmt::Display| {
        PyRuntimeError::new_err(format!(
            "Cannot load CPU ONNX Runtime at {}: {error}",
            path.display()
        ))
    };
    // The pinned ONNX Runtime DLL exports OrtGetApiBase. Its version string is
    // owned by that DLL, so copy it before dropping the library handle.
    unsafe {
        let library = Library::load_with_flags(
            path,
            LOAD_LIBRARY_SEARCH_DLL_LOAD_DIR | LOAD_LIBRARY_SEARCH_DEFAULT_DIRS,
        )
        .map_err(|error| fail(&error))?;
        let get_base = library
            .get::<unsafe extern "system" fn() -> *const OrtApiBase>(b"OrtGetApiBase\0")
            .map_err(|error| fail(&error))?;
        let api = get_base()
            .as_ref()
            .ok_or_else(|| fail(&"missing API base"))?;
        let version = (api.get_version_string)();
        if version.is_null() {
            return Err(fail(&"missing version string"));
        }
        Ok(CStr::from_ptr(version)
            .to_str()
            .map_err(|error| fail(&error))?
            .to_owned())
    }
}

#[pyfunction]
fn probe_cpu_bundle(runtime: PathBuf, assets: Vec<PathBuf>) -> PyResult<String> {
    for asset in assets {
        File::open(&asset)
            .and_then(|mut file| file.read_exact(&mut [0]))
            .map_err(|error| {
                PyOSError::new_err(format!(
                    "Cannot read vision asset {}: {error}",
                    asset.display()
                ))
            })?;
    }
    runtime_version(&runtime)
}

#[pymodule]
fn _rok_vision(module: &Bound<'_, PyModule>) -> PyResult<()> {
    module.add("__version__", env!("CARGO_PKG_VERSION"))?;
    module.add_class::<ocr::CpuOcr>()?;
    module.add_class::<template_match::FrameMatcher>()?;
    module.add_class::<template_match::ColorFrameMatcher>()?;
    module.add_function(wrap_pyfunction!(probe_cpu_bundle, module)?)?;
    module.add_function(wrap_pyfunction!(capture_pixels::decode_png, module)?)?;
    module.add_function(wrap_pyfunction!(capture_pixels::encode_png, module)?)?;
    module.add_function(wrap_pyfunction!(capture_pixels::capture_gray, module)?)?;
    module.add_function(wrap_pyfunction!(
        capture_pixels::flip_renderer_frame,
        module
    )?)?;
    module.add_function(wrap_pyfunction!(capture_pixels::capture_crop, module)?)?;
    module.add_function(wrap_pyfunction!(capture_pixels::resize_capture, module)?)?;
    module.add_function(wrap_pyfunction!(
        capture_pixels::display_difference,
        module
    )?)?;
    module.add_function(wrap_pyfunction!(capture_pixels::diagnostic_png, module)?)?;
    module.add_function(wrap_pyfunction!(template_match::match_template, module)?)?;
    module.add_function(wrap_pyfunction!(screen_pixels::color_row_counts, module)?)?;
    module.add_function(wrap_pyfunction!(screen_pixels::hsv_components, module)?)?;
    module.add_function(wrap_pyfunction!(screen_pixels::close_edges, module)?)?;
    module.add_function(wrap_pyfunction!(screen_pixels::pixel_mask, module)?)?;
    module.add_function(wrap_pyfunction!(screen_pixels::mask_components, module)?)?;
    module.add_function(wrap_pyfunction!(feature_pixels::pixel_difference, module)?)?;
    module.add_function(wrap_pyfunction!(feature_pixels::close_mask, module)?)?;
    module.add_function(wrap_pyfunction!(feature_pixels::line_segments, module)?)?;
    module.add_function(wrap_pyfunction!(feature_pixels::route_score, module)?)?;
    module.add_function(wrap_pyfunction!(feature_pixels::gray_feature, module)?)?;
    module.add_function(wrap_pyfunction!(feature_pixels::external_contours, module)?)?;
    module.add_function(wrap_pyfunction!(
        feature_pixels::viewport_card_shifts,
        module
    )?)?;
    Ok(())
}
