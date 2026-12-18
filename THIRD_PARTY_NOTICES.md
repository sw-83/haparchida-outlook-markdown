# Third-Party Notices

`haparchida-outlook-markdown` is licensed under the MIT License (see [LICENSE](LICENSE)). It contains only its own source code and bundles no third-party code or data.

## Libraries

| Package | Used for | License | Project |
| :--- | :--- | :--- | :--- |
| Python standard library | everything except `.pst` and `.ost` | Python Software Foundation License | https://www.python.org |
| libpff-python (libpff) | optional extra `[pst]`: reading `.pst` and `.ost` files; tested with 20261030 | LGPL-3.0-or-later | https://github.com/libyal/libpff |
| tzdata | installed on Windows only: time zone names for `--timezone` | Apache-2.0 | https://github.com/python/tzdata |

libpff is installed by you from PyPI and loaded as a separate library; you can replace it with your own build.

## File formats

- **`.pst`, `.ost`:** property numbers from the Microsoft Open Specifications (MS-OXPROPS, MS-PST).
- **`.olm`:** Microsoft publishes no description. The element names were taken from sample archives and compared with the schema file of [OLMReader](https://github.com/teverett/OLMReader) (BSD-2-Clause). No code was copied.

## Test data

All mails in `tests/` and `examples/` are invented. These public sample archives were used for the recorded test run in `docs/test-results.md` and are not included:

- [Aspose.Email-for-.NET](https://github.com/aspose-email/Aspose.Email-for-.NET) examples, MIT
- [java-libpst](https://github.com/rjohnsondev/java-libpst) test files, Apache-2.0 or LGPL-3.0
- [OLMReader](https://github.com/teverett/OLMReader) test file, BSD-2-Clause
- Duplex Apartment, BSI (2020) "Duplex Apartment Test Files," buildingSMART International, CC BY 4.0, <https://github.com/buildingsmart-community/Community-Sample-Test-Files>; a CDE register was derived from it

Outlook, Microsoft 365, macOS and other names are trademarks of their owners. This project is not affiliated with Microsoft or Apple.
