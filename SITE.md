# TuGame landing page

Static files, no build step. Served at https://astronien.github.io/TuGame/ (all links are relative, except in 404.html).

## At each release

Overwrite `version.json` with the real one:

    {"versionCode":30,"versionName":"0.22.0","apkUrl":"https://github.com/astronien/TuGame/releases/download/v0.22.0/TuGame-0.22.0.apk","sha256":"64 hex digits","size":112000000,"date":"2026-12-29","changelog":"ไทย","changelogEn":"English"}

The page reads the version, size, date, download link and SHA-256 from it. While the file is missing, has `"sample": true`, or its link does not start with `https://github.com/astronien/TuGame/`, every download button opens releases/latest instead.

## Files

| Path | What |
|---|---|
| `index.html` | The page. Thai and English side by side: `<span lang="th">` and `<span lang="en">`. Attributes use `data-en-…` |
| `assets/site.css`, `assets/site.js` | Styles and script. No libraries |
| `assets/logo.svg` | Used in the header, footer, favicon and og image. After changing it run `python tools/make_images.py` for `og.jpg` and the PNG icons |
| `assets/scene/w`, `assets/scene/p` | 90 frames of the real boot scene for the scroll sequence, wide and portrait. The order, the pauses and the captions are in `KEY` and `SAY` in `site.js` |
| `assets/video` | Muted loops (`-p` = crop for phones) and the launch video with captions |
| `assets/carts` | The app's own cartridge shapes with labels of invented games |
| `assets/fonts` | Subsets, see `OFL.txt`. Adding letters outside Thai and basic Latin needs a new subset |

The store footage has the console logos on the tiles painted out, here and in the launch video.
