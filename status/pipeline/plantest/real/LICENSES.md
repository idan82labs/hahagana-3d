# Real drawings by others, for tests only
**The two scans are not in the repository** (`.gitignore` here): the Library of Congress says "No known restrictions", which is less than a certain public domain. Everybody may fetch them; `../exam.py library offices` and `../real_check.py` use them when they are here and say so when they are not:

    cd status/pipeline/plantest/real
    curl -fo habs_pa6754_library_floor1.tif https://tile.loc.gov/storage-services/master/pnp/habshaer/pa/pa4000/pa4072/sheet/00004a.tif
    curl -fo habs_ca334_offices_floor1.tif  https://tile.loc.gov/storage-services/master/pnp/habshaer/ca/ca0200/ca0212/sheet/00002a.tif

Two sheets of the Historic American Buildings Survey (HABS), one bit per pixel, 400 dpi, from the Library of Congress, Prints & Photographs Division, Washington, D.C., fetched on 2026-12-28. Measured drawings made for the National Park Service, a work of the United States government; rights statement in both catalogue records: "No known restrictions on images made by the U.S. Government; images copied from other sources may be restricted." The offices sheet is itself based on the architect's drawing of 1893.

| file | what | source | credit asked for on the sheet |
|---|---|---|---|
| `habs_pa6754_library_floor1.tif` (810 KB) | Free Library of Philadelphia, Thomas Holme Branch, first floor plan, 1/4" = 1'-0", sheet 4 of 6 | https://www.loc.gov/pictures/item/pa4072/ (`…/pa4072/sheet/00004a.tif`) | Historic American Buildings Survey, National Park Service, Robert R. Arzola, 2008 |
| `habs_ca334_offices_floor1.tif` (593 KB) | Bradbury Building, Los Angeles, first floor plan, 3/32" = 1'-0", sheet 2 of 12 | https://www.loc.gov/pictures/item/ca0212/ (`…/ca0212/sheet/00002a.tif`) | Historic American Buildings Survey, Nikolaos Papademetropoulos, 1968 |

Also used in tests, files without any statement of a licence, never stored here: page 2 of the US Air Force standard design "CES Administration Building" (2018), page 9 of the VA "CBOC Prototype, Proposed Layouts" (2014), and page 2 (or the whole file) of two standard designs of the US Army Corps of Engineers, Engineering and Support Center, Huntsville: "One Company Headquarters Fire Station" (2021, 6 pages) and "School Age Center 6-10, Medium" (2022, 14 pages); addresses in `expect.json`. All four are made by or for the United States government.

`expect.json`: what can be counted or read on the four sheets (`../real_check.py` compares results with it).
