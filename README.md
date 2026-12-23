<!-- SPDX-License-Identifier: Apache-2.0 -->
<!-- Copyright 2026 Minison434 -->
# webkit-adblock-lite

![Diagram: filter lists go through the converter into a compiled cache used by a WebKitGTK browser](docs/cover.png)

A script that turns Adblock Plus filter lists (EasyList and similar) into WebKit content blocker JSON with a limited number of rules, plus a patch that lets the BadWolf browser reuse the compiled filter.
For people who run a WebKitGTK or WPE browser on a weak device where uBlock Origin is not available or too heavy.

[Russian version](README.ru.md)

## Tested on

One device: a tablet with OMAP4430 and 1 GB of RAM, Alpine armv7, BadWolf 1.4.0.

Other browsers that accept WebKit content blocker JSON should be able to use the output, because the format is the same. We have not tried any. WPE has not been tried either.

## Measurements

| What | Before the patch | After the patch |
|---|---|---|
| Time until the filter is loaded at browser start, file with about 16.7 thousand rules | 45 to 52 s, on every start | 2 to 3 s, when the cache exists |

These numbers come from our work log on the tablet above. We did not keep a measurement script or the number of repeats. The first start after the JSON changes still compiles the whole file.

**Blocking quality was not measured.** We do not know how many ads get through.

## What works and what does not

Converted:

| List syntax | Result |
|---|---|
| `\|\|domain^`, `\|start`, `end\|`, `*`, `^`, plain substrings | `url-filter` |
| `@@` exceptions | `ignore-previous-rules`, at most 4000 |
| `$third-party`, `$first-party`, `$3p`, `$1p`, with `~` | `load-type` |
| `$script`, `$image`, `$stylesheet`, `$font`, `$media`, `$xmlhttprequest`, `$xhr`, `$subdocument`, `$popup` | `resource-type` |
| `$domain=` | `if-domain` or `unless-domain` |
| `$match-case` | case-sensitive filter |
| `$important` | the option is ignored, the rule is kept |
| `##selector`, `domain##selector` | `css-display-none` |

The whole rule is dropped:

- any option not in the table above, for example `csp`, `redirect`, `removeparam`, `badfilter`, `document`, `elemhide`, `generichide`, `denyallow`. The script has a list named `BAD_OPTS`, but the code does not read it: every unknown option drops the rule;
- `websocket`, `ping`, `other`, `object`, `object-subrequest`, also with `~`;
- negated resource types such as `~image` or `~xhr`;
- regular expression rules (`/.../`), rules with non-ASCII characters, rules with `|` in the middle;
- patterns without an anchor that are shorter than 4 characters;
- `$domain=` with a positive entry the script cannot express, such as `example.*`;
- hiding exceptions `#@#`, extended syntax `#?#` and `#$#`, scriptlets `+js`;
- selectors with a pseudo-class or parentheses (`:has()`, `:not()`), braces or a backslash;
- hiding rules that list only negated domains.

Converted, but **not exactly** as in the list:

- if `$domain=` or a hiding rule has both positive and `~` domains, the `~` part is lost;
- because `#@#` is dropped, some elements may be hidden although the list makes an exception;
- `^` at the end of a pattern requires one more character, so an address that ends right there does not match;
- `$subdocument` becomes the WebKit type `document`, which also covers opening such an address as a page;
- a `$domain=` entry also matches its subdomains, but a `~` entry that is lost does not exclude them.

### Built-in allow rules

The script always appends 9 allow rules at the end. They are hard-coded:

- all requests to `youtube.com`, `googlevideo.com`, `ytimg.com`, `ggpht.com` are not blocked;
- `media` and `raw` (XHR) requests on pages of `youtube.com`, `googlevideo.com`, `ytimg.com`, `google.com`, `youtube-nocookie.com` are not blocked.

This was our choice to keep video working. If you want other behaviour, edit the two lists in `adblock2webkit.py`.

### The rule budget

`budget` is the second argument. It is **not** a strict limit and it cuts in this order:

- generic hiding rules, the 9 allow rules and up to 4000 exceptions are always written, so a small budget can be exceeded;
- network rules that are not `||domain` rules come next, then per-domain hiding rules;
- `||domain` blocking rules get what is left, and **never more than 3000**, whatever the budget is. They are taken in input order, so put the most important list first.

So a low budget removes domain blocking first. Measured on EasyList version 202612140937 (14 December 2026):

| Budget | Rules written | Network block rules | Per-domain hiding rules |
|---|---|---|---|
| 5000 | 5000 | 1249, **none of them `\|\|domain`** | 3136 |
| 10000 | 10000 | 4174 | 5211 |
| 15000 or 20000 | 10075 | 4249 | 5211 |

### How much is dropped from a real list

EasyList 202612140937, budget 20000:

- network rules: 56315 lines, 884 unsupported (1.6%), 55431 converted (53604 `||domain` blocks, 1249 other blocks, 578 exceptions);
- of the 53604 `||domain` blocks only 3000 are written, **50604 are cut**;
- element hiding: 24915 lines, 23191 used, 935 unsupported selectors, 632 exceptions or extended syntax, 157 with only negated domains.

The file used on the tablet was built from EasyList, a copy of EasyList from the AdGuard filter mirror and RU AdList with budget 20000. The published script gives 16681 rules from the same files (the file we used had two more allow rules for one site).

## Requirements

- Python 3.8 or newer, no extra packages.
- For the patch: BadWolf 1.4.0 sources, a C compiler, `ninja` or `samurai`, WebKitGTK development files (we used `webkit2gtk-4.1-dev` on Alpine).

## Install

### 1. Get the lists and convert them

Download the lists from their official addresses. They have their own licenses, see [THIRD-PARTY.md](THIRD-PARTY.md).

```sh
curl -L -o easylist.txt https://easylist.to/easylist/easylist.txt
curl -L -o ruadlist.txt https://easylist-downloads.adblockplus.org/advblock.txt   # optional
python3 adblock2webkit.py content-filters.json 20000 easylist.txt ruadlist.txt
python3 validate.py content-filters.json
```

The conversion can be done on a stronger computer. Copy only the JSON to the device.

`validate.py` is a rough check, not the WebKit compiler. It reports any `{` in a filter, even an escaped one: with our three lists it flags one such rule. The file with that rule is the one we used on the tablet.

### 2. Give it to BadWolf

```sh
mkdir -p ~/.config/badwolf
cp content-filters.json ~/.config/badwolf/
```

Stock BadWolf already reads this file. The patch is only needed to avoid compiling it at every start.

### 3. Build BadWolf with the patch

We built it as an Alpine package (`abuild`) with this patch added. The manual commands below follow the upstream build steps; **we have not run them in this form**.

```sh
curl -L -O https://hacktivis.me/releases/badwolf/badwolf-1.4.0.tar.gz
tar -xzf badwolf-1.4.0.tar.gz
cd badwolf-1.4.0 || exit 1
patch -p1 < /path/to/webkit-adblock-lite/badwolf/patches/0001-load-compiled-content-filter-cache.patch
WITH_WEBKITGTK=4.1 ./configure && ninja
./badwolf
```

The patch applies to the 1.4.0 release with an offset and no fuzz. It also applies to upstream commit `6274ebc` (not built from that commit).

Try the binary from the build directory first. `ninja install` puts it under `/usr/local`; upstream has no uninstall target.

On postmarketOS with a custom kernel: installing packages can run `mkinitfs`, which may overwrite your kernel partition. Check your setup before `apk add`.

## Check

Start `badwolf` from a terminal and read the messages:

- `content-filter loaded, adding to content-manager` means the filter is active;
- `failed to compile content-filters.json` or `failed to load content-filter` means **the browser is running without blocking**.

The compiled file is `~/.cache/badwolf/filters/ContentRuleList-a`. With the patch, the second start should be much faster than the first.

Tests of the script, no network needed:

```sh
python3 -m unittest discover -s tests
```

## How the cache works, and its risks

The patch compares only two modification times: if `ContentRuleList-a` is not older than `content-filters.json`, it is loaded without compiling.

- `ContentRuleList-a` is an internal file name of WebKit. If another WebKit version names it differently, the patch never finds it and compiles at every start, as before.
- If the cached file cannot be loaded (for example it is damaged, or a WebKit update changed the format), the browser prints an error and runs **without the filter**. It does not recompile by itself.
- If you replace the JSON with a file that keeps an older time (`cp -p`, unpacking an archive), the old cache stays in use.

Reset the cache in all these cases, also after a WebKit update:

```sh
rm ~/.cache/badwolf/filters/ContentRuleList-a
```

## Roll back

```sh
rm ~/.config/badwolf/content-filters.json
rm -r ~/.cache/badwolf/filters
```

To remove the patch, use the BadWolf package of your distribution again and delete the files you installed under `/usr/local`.

## Common problems

| Problem | What to do |
|---|---|
| New rules have no effect | `touch ~/.config/badwolf/content-filters.json` or delete the cache file |
| `failed to load content-filter` | Delete the cache file and start again |
| A site is broken | Remove the filter file to confirm, then remove the matching rule from your list or add an `@@` exception |
| Few ads are blocked | Check the order of the input lists: only the first 3000 `\|\|domain` rules are used |

## What we use now

On the tablet the main browser is now **Firefox ESR with uBlock Origin**; BadWolf stays as a spare. The switch was made on 14 December 2026. Our notes do not record the reason in words, so we do not give one.

What we did measure on 23 December, Firefox only, with the screen locked (rendering not included): a Wikipedia article loaded in 19.2 to 23.5 s with a warmed-up uBlock Origin (3 runs) and in 18.7 to 23.6 s without it (2 runs); uBlock Origin used 25 s of CPU within a 42 s window on such a page (one run). We have no comparable numbers for BadWolf.

If uBlock Origin runs acceptably on your device, it supports far more of the list syntax than this script.

## Related

- [omap4-sgx540-wayland](https://github.com/Minison434/omap4-sgx540-wayland): GPU work for the same tablet.

## License

Script, tests and documentation: Apache-2.0. The BadWolf patch: BSD-3-Clause. See [LICENSE](LICENSE), [NOTICE](NOTICE), [THIRD-PARTY.md](THIRD-PARTY.md) and [LICENSES/](LICENSES/).

Copyright 2026 Minison434. Made with Claude, an AI model by Anthropic. Not affiliated with or endorsed by Anthropic.
