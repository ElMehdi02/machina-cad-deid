## Development Status

The project currently includes working prototypes for:
- File inventory and format detection
- Basic sensitive-information detection
- Consistent pseudonymization
- PDF processing
- OCR-based image processing
- DXF CAD processing
- ZIP archive processing
- Folder-level pipeline integration

All 17 current automated tests pass using synthetic data.

### Limitations

This prototype does not yet support STEP, SolidWorks,
Inventor, or all native engineering file formats.

It also requires additional work for private filenames,
hidden metadata, embedded files, assembly references,
complex CAD objects, and comprehensive privacy validation.

Passing the current tests does not certify that real
engineering files are fully de-identified.