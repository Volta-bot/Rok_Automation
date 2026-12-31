# Portable release spec delta

## MODIFIED Requirements

### Requirement: Produce the portable release

The Windows build SHALL use PyInstaller to collect the windowed launcher, console worker, shared runtime, recognition templates, CPU OCR extension, required inference libraries, model files, and character dictionary in a portable Windows x64 bundle.

#### Scenario: The Windows build succeeds

- **WHEN** the build runs in the prepared Windows environment and completes its smoke checks
- **THEN** it writes `dist/ROKauto-windows-x64.zip` and a matching `.zip.sha256` file
- **AND** the bundle includes portable setup instructions and the build environment's dependency versions

#### Scenario: The build runs on another operating system

- **WHEN** the portable build script is invoked on a non-Windows host
- **THEN** it exits with a Windows build requirement

#### Scenario: The ZIP is extracted on a clean Windows x64 machine

- **WHEN** the extracted worker runs with network access blocked and without a pre-existing model cache, external Python installation, Rust toolchain, or GPU inference runtime
- **THEN** it recognizes text offline with the included CPU engine and bundled assets

### Requirement: Verify the packaged worker

The build SHALL check offline CPU OCR inference through the packaged Rust backend, readability of bundled PNG templates, Tk initialization, and CLI help from the bundled worker before publishing the archive.

#### Scenario: The built-in smoke test runs

- **WHEN** the packaged worker is given `--self-test`
- **THEN** it exercises CPU OCR through the bundled Rust backend while network access is blocked and verifies a known Vietnamese recognition result
- **AND** it verifies that a Tk app can launch the bundled worker and read its CLI help

#### Scenario: A required OCR asset is missing

- **WHEN** the extension, model, dictionary, or required CPU inference library is unavailable in the extracted bundle
- **THEN** the smoke test fails with a dependency or initialization error and the build does not publish the ZIP
