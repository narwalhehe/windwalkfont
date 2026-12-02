# windwalkfont

Tools and documentation for building a Chinese TrueType font (`NSTMKai.ttf`) from the National Science and Technology Museum (NSTM) Industrial History of Taiwan copper mold archive (`https://iht.nstm.gov.tw/industry/index.asp?m1=3&m2=85`), referencing [chen17/windwalk](https://github.com/chen17/windwalk/blob/master/genwwnkt0.py).

## Dataset Summary

- **Source listing**: `https://iht.nstm.gov.tw/industry/index.asp?m1=3&m2=85`
- **Example original file**: `https://iht.nstm.gov.tw/files/a/13-001%E7%81%B0%E9%9A%8E-%E6%96%B0%E5%88%9D%E8%99%9F.jpg`
- **Listing pages crawled**: 630 pages (`cls=1`, `page=1`–`630`; `cls=2` and `cls=3` contained 0 items)
- **Unique item IDs found**: 3,775
- **Items without a font (`字體`) image**: 19 (e.g., `id=9753`)
- **Unique font (`字體`) images downloaded**: 3,773 files (~110 MB total; 0 failed)

### Image Dimensions

All images were downloaded at their original server resolution from `https://iht.nstm.gov.tw/files/a/...` (not HTML-scaled thumbnails).

| Dimensions (W×H) | Count | Notes |
| --- | ---: | --- |
| 600×600 | 2,395 | e.g., `13-001灰階-新初號.jpg` (28,165 bytes), `03-070.jpg` |
| 480×480 | 1,330 | e.g., `001.jpg`–`015.jpg` (native server resolution) |
| 667×500 | 40 | |
| 300×600 | 7 | |
| 524×450 | 1 | |
| **Total** | **3,773** | |

## Font Generation Pipeline

1. **Download font images**: `download_nstm_fonts.py` crawls all 630 listing pages and 3,775 detail pages asynchronously (`aiohttp` without session cookies to avoid ASP session serialization) and downloads the `字體` (`mp=1`) images.
2. **Convert JPGs to SVGs**: `convert_to_svg.py` maps 2,152 unique Unicode characters (preferring `600×600` and `新初號` images when multiple molds exist), preprocesses each image with Pillow (`MedianFilter(3)` → binary threshold at `150` → `BoxBlur(2)`), and traces outlines with `potrace -s`.
3. **Build TrueType font**: `build_ttf.py` imports all 2,152 SVG outlines into FontForge (`ascent=800`, `descent=200`, `encoding=UnicodeFull`) to generate `NSTMKai.sfd` and `NSTMKai.ttf`.

## Requirements

- Python 3 (`aiohttp`, `pillow`, `numpy`)
- `potrace`
- `fontforge`

## Usage

```bash
python3 download_nstm_fonts.py
python3 convert_to_svg.py
fontforge -script build_ttf.py
```

