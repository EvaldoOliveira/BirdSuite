# Third-party components

BirdSuite itself is licensed [CC BY-NC-SA 4.0](LICENSE).
The parts below were made by others and keep their own licences.

## Models

| Component | Source | Licence |
|---|---|---|
| BirdNET V2.4 (`model/BirdNET_GLOBAL_6K_V2.4_*`) and BirdNET 6K (`model/BirdNET_6K_GLOBAL_MODEL*`) | [BirdNET-Analyzer](https://github.com/kahst/BirdNET-Analyzer), K. Lisa Yang Center for Conservation Bioacoustics, Cornell Lab of Ornithology, and Chemnitz University of Technology | [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/) |
| BirdNET+ V3.0 preview 3.1 (audio and geo models, labels), fetched at installation from [birdsuite-assets](https://github.com/EvaldoOliveira/birdsuite-assets) | [BirdNET Live app](https://github.com/birdnet-team) by the BirdNET team | Model weights: [Apache License 2.0](https://www.apache.org/licenses/LICENSE-2.0) (the app's `MODEL_LICENSE`), under the BirdNET Acceptable Use Policy (the app's `ACCEPTABLE_USE.md`) |

## Pictures and data fetched at installation or on use

| Component | Source | Licence |
|---|---|---|
| Species drawings (optional, `scripts/drawings_install.sh`) | [huashu-bird-sticker](https://github.com/alchaincyf/huashu-bird-sticker) by Huashu (Bird Album) | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), credit shown under each drawing |
| Species photos | [Wikipedia](https://www.wikipedia.org) / Wikimedia Commons | Each picture's own licence, shown with its author |
| Reference recordings | [xeno-canto](https://xeno-canto.org) | Each recording's own licence, shown with its recordist |
| eBird species codes (`scripts/ebird.php`) | [eBird / Clements Checklist](https://www.birds.cornell.edu/clementschecklist/), Cornell Lab of Ornithology | eBird taxonomy terms of use |

The other data sources (GBIF, RESOLVE Ecoregions, ESA WorldCover, OpenStreetMap Nominatim, IBGE) are credited with
their licences in the README, section *Licence and credits*.

## Bundled libraries

| File | Component | Licence |
|---|---|---|
| `homepage/static/Chart.bundle.js` | [Chart.js](https://www.chartjs.org) 2.9.4 | MIT |
| `homepage/static/chartjs-plugin-trendline.min.js` | [chartjs-plugin-trendline](https://github.com/Makanz/chartjs-plugin-trendline) | MIT |
| `homepage/static/dialog-polyfill.js`, `.css` | [dialog-polyfill](https://github.com/GoogleChrome/dialog-polyfill), Google | BSD 3-Clause |
| `homepage/static/plupload.full.min.js` | [Plupload / mOxie](https://www.plupload.com) 1.5.7, Moxiecode Systems AB | GPL 2.0 |
| `homepage/static/qrcode.min.js` | [qrcode-generator](https://github.com/kazuhikoarase/qrcode-generator), Kazuhiko Arase | MIT |
| `scripts/adminer.php`, `scripts/adminer.css` | [Adminer](https://www.adminer.org) 4.8.1, Jakub Vrana | Apache 2.0 or GPL 2.0 |
| `homepage/static/NotoSans{Arabic,JP,KR,Thai}-Regular.ttf` | [Noto Sans](https://fonts.google.com/noto), Google | [SIL Open Font License 1.1](https://openfontlicense.org) |
| `homepage/static/RobotoFlex-Regular.ttf`, `.woff2` | [Roboto Flex](https://github.com/googlefonts/roboto-flex), Google | [SIL Open Font License 1.1](https://openfontlicense.org) |

Python packages are installed from PyPI at installation (`requirements.txt`) and keep their own licences; they are not
part of this repository.
