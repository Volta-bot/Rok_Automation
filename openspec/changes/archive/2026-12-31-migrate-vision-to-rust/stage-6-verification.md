# Stage 6 verification

The capture bridge handles screenshot and template PNGs, MuMu's bottom-up RGBA buffer, shared grayscale conversion, landscape crop and resize, display comparison, and diagnostic PNGs. Python still owns the frame cache, capture and retry sequence, click mapping, and diagnostic filenames. The renderer returns independent pixels before the ctypes buffer goes out of scope.

## Defaults and compatibility

| Operation | Default when the current wheel is available |
| --- | --- |
| Standard PNG decoding and encoding, MuMu renderer conversion, landscape crop coordinates, and diagnostic placeholders | Rust |
| Shared BGR-to-gray conversion, capture resizing, and native-versus-ADB display comparison | OpenCV, based on the local timing comparison |
| Other file formats and PNG variants that need EXIF orientation, animation, or 16-bit gamma-aware grayscale handling | OpenCV compatibility decoder |

`ROK_CAPTURE_PIXELS=rust` exercises the native capture implementations where supported. `ROK_CAPTURE_PIXELS=opencv` selects the reference. OpenCV remains a dependency for these paths, template and OCR interpolation, and feature comparisons. NumPy remains the array interface for Python callers and is used for frame validation, image regions, and workflow statistics. The launcher and the game capture and diagnostic modules use the bridge for image operations. The Rust diagnostic renderer shows text in a bitmap font and retains the existing message and failure reason.

## Comparison and tests

- All 145 repository PNGs in `templates/` and `tests/fixtures/` decoded byte for byte with the OpenCV reference in both color and grayscale. Grayscale decoding preserves PNG gamma metadata handling for 8-bit color, which differs from converting a decoded BGR screenshot. [OpenCV PNG decoder](https://github.com/opencv/opencv/blob/4.11.0/modules/imgcodecs/src/grfmt_png.cpp), [libpng RGB-to-gray implementation](https://github.com/pnggroup/libpng/blob/libpng16/pngrtran.c)
- The 315-test suite passed with Rust and OpenCV selected. The 118 capture and diagnostic tests also passed with the default selection. Coverage includes bounded file-frame caching, live frame retention, Unicode paths, alpha and high-bit-depth PNG inputs, strided image export, renderer buffer ownership, landscape normalization, display matching and fallback, error placeholders, and launch recovery.
- Sampled integer and fractional area resizes and bilinear resizes matched byte for byte on the benchmark inputs. Normalization tests cover the canonical frame, centered crops, noncanonical sizes, and interpolation parity. [OpenCV resize implementation](https://github.com/opencv/opencv/blob/4.11.0/modules/imgproc/src/resize.cpp)

Warmed local timings on a 1920×1080 fixture capture include the Python–Rust boundary. Times are in milliseconds.

| Operation | OpenCV median / slowest | Rust median / slowest |
| --- | ---: | ---: |
| PNG decode | 14.016 / 14.884 | 4.789 / 5.196 |
| PNG encode | 13.898 / 14.337 | 4.351 / 4.933 |
| Resize to 1280×720 | 1.549 / 1.776 | 1.964 / 2.205 |
| BGR to gray | 0.352 / 0.528 | 1.138 / 1.430 |

## MuMu and package

The check started MuMu #0 and captured its live renderer and ADB displays at 1920×1080. Rust, OpenCV, and the default selection measured the same mean pixel difference of `0.5809`, accepted the matching displays, and rejected a deliberately mismatched frame. All three normalized to 1280×720, found City at `(34, 516, 51, 44)`, and preserved the image through a PNG round trip. The capture connection was released, and MuMu #0 was shut down and verified stopped.

The fresh portable Windows x64 ZIP is 121,739,769 bytes with SHA-256 `e708900d49ed449d7a6ba6c9f616cf254a8bf0b7c9e3b2d8e0924a21863462fe`. The extracted worker used the pinned CPU OCR runtime, opened all 113 bundled templates, generated and decoded a Rust diagnostic image, and passed the Tk and worker launch checks.
