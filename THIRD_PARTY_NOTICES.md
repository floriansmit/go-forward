# Third-party software notices

## DFM Generator

GO-Forward can launch **DFM Generator** as a separate external executable.

- Project: [JointFlow/DFMGenerator](https://github.com/JointFlow/DFMGenerator)
- Developers: Michael J. Welch and contributors
- Licence: Apache License 2.0
- Bundled binary: `external-tools/DFMGenerator/DFMGenerator_GRDECL.exe`
- SHA-256: `6701A57EC1B546487EBAE2CDEB4690CE57FA75D8D2F72734512770590DB47967`

The binary is temporarily redistributed with GO-Forward so the demonstrator can be used while the official upstream release is being prepared. It is an independent component and is **not** GO-Forward dashboard source code. The GO-Forward MIT licence does not apply to DFM Generator.

Users may instead select another local DFM Generator executable in the dashboard. When an official upstream release becomes available, obtain future versions from the JointFlow repository above.

The Apache 2.0 licence text distributed with this binary is available at `external-tools/DFMGenerator/LICENSE-Apache-2.0.txt`.

## Sea-level reference tables

The five original DAT files in `dashboard/data/sea_level` come from [EarthByte pyBacktrack](https://github.com/EarthByte/pyBacktrack/tree/09086404dd577e6d0e67a39cc5afa3935df599de/pybacktrack/bundle_data/sea_level). The accompanying Readme.txt lists the original Haq publications and digitisation details. The Miller 2024 table is from Miller et al., *Global mean and relative sea-level changes over the past 66 Myr* (2024). The repository's GPL v2 licence is included alongside the tables.

Miller2005_Sahagian.csv contains the age and sea-level columns of the [RPANDA 2.5 sealevel dataset](https://github.com/cran/RPANDA/blob/110f3470b3315e3fc9bd57be0c221dc87230bb42/data/sealevel.rda), converted from an R dataframe to CSV. RPANDA distributes this dataset under GPL-2 and cites [Miller et al. (2005)](https://doi.org/10.1126/science.1116412). Source ages are in Ma and levels in metres. The dashboard sorts ages and uses the last listed value where a digitisation gives multiple levels at one age.
