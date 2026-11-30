# Third-party software

## DFM Generator

GO-Forward can launch **DFM Generator** as a separate executable for dynamic fracture modelling. DFM Generator is developed independently by Michael J. Welch and contributors and is licensed under the Apache License 2.0.

The current GO-Forward demonstrator temporarily includes the approved binary at:

```text
external-tools/DFMGenerator/DFMGenerator_GRDECL.exe
```

This inclusion makes the demonstrator usable while the official upstream distribution is being prepared. It does not make DFM Generator part of the GO-Forward dashboard code. The dashboard starts it as a separate process, and users can select another local executable in **FFM Run DFM**.

Future official versions should be obtained from [JointFlow/DFMGenerator](https://github.com/JointFlow/DFMGenerator).

## Licence boundary

- GO-Forward source code and documentation: [MIT License](https://github.com/floriansmit/go-forward/blob/main/LICENSE).
- Bundled DFM Generator binary: Apache License 2.0, reproduced in `external-tools/DFMGenerator/LICENSE-Apache-2.0.txt`.
- Bundled binary SHA-256: `6701A57EC1B546487EBAE2CDEB4690CE57FA75D8D2F72734512770590DB47967`.

For the full attribution and redistribution notice, see [THIRD_PARTY_NOTICES.md](https://github.com/floriansmit/go-forward/blob/main/THIRD_PARTY_NOTICES.md).
