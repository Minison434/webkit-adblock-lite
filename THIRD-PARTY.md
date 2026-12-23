<!-- SPDX-License-Identifier: Apache-2.0 -->
<!-- Copyright 2026 Minison434 -->
# Third-party code and data

## BadWolf

- Author: Badwolf Authors, https://hacktivis.me/projects/badwolf
- License: BSD-3-Clause
- What is here: only a patch against `badwolf.c` (`badwolf/patches/`). The patch contains a few unchanged lines of context. No other BadWolf file is included.
- Base: release 1.4.0, https://hacktivis.me/releases/badwolf/badwolf-1.4.0.tar.gz
  (sha256 `9542978a77fef179e386d803cc3dad340202c354c09201d4200c93b0c95b59d3`).
- Changed: load the compiled content filter from the cache when it is not older than the JSON file.

## Filter lists (not included)

Neither the lists nor any JSON generated from them is in this repository. Generated JSON is a derivative of the lists, so their licenses apply to it.

| List | Official address | License |
|---|---|---|
| EasyList | https://easylist.to/easylist/easylist.txt | GPL-3.0-or-later or CC BY-SA 3.0 (or later), per https://easylist.to/pages/licence.html. The file header links to that page |
| RU AdList | https://easylist-downloads.adblockplus.org/advblock.txt | The file header states CC BY 3.0, http://creativecommons.org/licenses/by/3.0/ |

The licenses were read in December 2026. Check them again before you share generated files.

The test list `tests/list-example.txt` was written for this project and uses only reserved example domains.

## License texts

`LICENSES/Apache-2.0.txt` is the standard Apache License 2.0 text. `LICENSES/BSD-3-Clause.txt` is the text shipped in the BadWolf sources, with the copyright lines filled in.
