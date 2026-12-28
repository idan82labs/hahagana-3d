# STATUS Business House, Nesher: interactive 3D model

The whole building with its 93 offices, furniture options, plaza and surroundings, in real time in the browser. Three.js with own shaders, and an own ray tracing engine in Rust that runs both in the page (WebAssembly + GLSL) and as a native renderer.

**State: 27 December 2026.** Complete for a viewer on computers and phones. What is simplified, missing or not proven stands under [Known gaps](#known-gaps).

## Run it

```
python3 -m http.server 8080        # in the root of the repository
http://localhost:8080/status/      # WebGL2, no build step
```

`node tools/release.mjs --out dist --check` makes the packed version for hosting (see the head of the file). `node tools/poster.mjs` draws the pictures behind the loading line again, which is needed when the house or its surroundings look different in the opening view.

## Rendering: state against the specification

Checked against the code on 25 December, the lines on WebGPU and speed on 26 December. "Partly" names the approximation.

| | Works | Partly | Missing |
|---|---|---|---|
| Architecture | Macs, and phones whose visitor asks for it, draw with WebGPU and own WGSL compute shaders for live rays ([src/wg](src/wg/README.md)); ray hierarchy built in Rust and walked in own shaders; several bounces of light, computed per floor by the Rust path tracer (sun, sky and lamps apart); samples collected over time and denoised; linear HDR, AgX | drawn picture plus live rays (mirror images, gathered light); progressive path tracing as photo mode, in Rust on the processor, started by hand; a path tracer for WebGPU in WGSL compute shaders ([src/gpu](src/gpu/index.js)) that refines the picture whenever the camera rests: comes with the best quality or from the quality menu ("Path tracing at rest"), on computers with a graphics card and for now only inside the building; its light differs from the Rust path tracer by −6.6 to +2.9 % in the views measured (office in the morning −1.8 %, entrance +2.9 %, lobby −6.6 %, not explained; empty test room within 1.9 %); in the three views measured inside it changes the average brightness of the live picture by at most .6 % and single areas by up to 4.7 %; its speed on a real graphics card is not measured; a second one for phones follows 1.4 million paths a second in Safari on an M1 and is switched off, because it still sees people as coarse models and builds the scene of an office again and again | the full version for computers draws with WebGL2 and GLSL, not with WebGPU; drawing driven by the graphics card (Safari checks such calls anew in every frame, which costs more than it saves) |
| Geometry | everything generated from the plan data in metres; bevels, joints, gaskets, screws, hinges as geometry | rounded furniture has a fixed tessellation; relief only by steep parallax (slats, wide joints) and normal maps; three or four fixed levels of detail with a soft change | adaptive tessellation, true micro displacement, clusters with continuous detail |
| Materials | GGX with compensation for multiple scattering, Fresnel, clear coat, cloth sheen, brushed metal; coated solar glass with its own transmission and absorption; textures without visible repeat; dust, wear, smudges, uneven roughness | texture sets have 1024 pixels: soft when seen from less than about 40 cm; two layers at most | |
| Light | sky computed for date and hour as HDR light source; lamps with real lumens, colour and beam; contact shadows; haze and volumetric clouds | shape of long and flat lamps simplified in the live rays; refraction only in flat panes | light shafts in rooms |
| Camera | exposure in real units, real focal lengths, temporal anti-aliasing, glare, vignette, local contrast | depth of field only in photo mode | |
| Performance | the quality finds its own place, on computers and phones: it climbs as far as the graphics card allows, up to every pixel, the densest rays and path tracing at rest, and gives way when fewer than 24 pictures a second hold, rays first and pixels last (14 steps on a computer; [ladder.js](src/core/ladder.js)); what has held is remembered for the next visit; timers per pass; a performance test in the quality menu; files arrive in order of importance; own renderer for phones, one storey in memory at a time, live rays on request ([Phones](#phones)); computers with a weak graphics card get the same renderer by themselves ([Weak computers](#weak-computers)); if the phone closes the page all the same, every next start is lighter than the one before ([what happens then](#when-a-visit-breaks-off)) | memory limits are kept on phones only, and measured in Safari on a Mac and on a simulated iPhone; frame rates measured on Macs with an M1 ([Phones](#phones)) | measurements on a real iPhone and on a strong graphics card |
| Checking | pictures from the running application, compared with the brochure by eye and by numbers and with path traced references; close-ups of 60 components from 20 to 50 cm, every fault measured and listed | the close-ups gave 186 faults: 144 repaired and checked, 25 repaired but not looked at again, 6 open (one that a visitor can see: on phones by day the top of the dark plinth with the letters STATUS in the lobby is 25 to 30 % too bright), 11 seen once and not confirmed; the moving camera was not examined | comparison of the whole material library with photographs |

## Phones

Phones, weak computers and for now every Mac get the fast version: a renderer of its own with one pass over the scene ([lite.glsl.js](src/render/glsl/lite.glsl.js)) instead of the forty passes of the full version, made for the iPhone 15 and later. A browser gives no number for the memory a page may use, so it is built against the published limits and counted byte by byte.

**Phones draw straight to the screen** (since release 39, [direct.js](src/render/direct.js)). Until then the picture went through several images in between (16 bits per colour, the pictures before it, glare) and was read back to measure its brightness. On a real iPhone 17 Pro that broke off again and again, and nothing told us why. So a phone now does what every ordinary three.js page does: every surface writes the colours of the screen, the canvas smooths the edges with four samples per pixel, nothing is kept from one picture to the next, nothing is read back, and the canvas keeps its size. The exposure follows from the hour outside, and in a room from the light at the camera and the share of the windows in the picture (`plain` in [exposure.js](src/render/exposure.js)). Compared in seven views from noon to dusk, colours and brightness are close to those of release 38 and the picture is sharper; the view out of an office at dusk is darker. Lost: glare around lamps, sharpening, and about half of the exposure of single regions. `?direct=0` draws as before.

**Far things are light** (since release 40). Safari draws in a process of its own, which keeps about a hundred bytes for every corner of a picture until the picture is complete ([WebKit 336755](https://bugs.webkit.org/show_bug.cgi?id=336755)), and that process has a limit of its own (crash reports that others have published name 300 MB on the iPhone 13 and 14, 600 on the 16 Pro). The opening view had 1.41 million corners, now it has .56, and nothing that covers a pixel is missing:

- **Closed storeys show pictures of themselves** ([rooms.js](src/world/rooms.js)). Behind the panes of a closed storey stand no real rooms but 1,100 to 1,700 rectangles, where walls, columns, tables, cupboards and chairs stand, and on them what our path tracer in Rust saw there ([rooms.rs](engine/crates/rt-bake/src/rooms.rs)): once by daylight, once with all lamps on, mixed in the browser by the hour and by the lamps of every office. So the view into the rooms shifts correctly when the camera moves. Until release 39 the closed storeys were empty shells with lamps; now desks, monitors and shelves can be seen, for 4,400 to 7,000 corners a storey (half of them drawn at a time) instead of about 17,000. The real rooms are there as soon as a storey is opened or entered. The pictures take 16 MB on the graphics card, and 24 more for sharper ones that come later (not at levels 2 and 3). They always show the furniture of the plan, not a fit-out that the visitor has picked, and no people. Made again with [pipeline/rooms/rooms.py](pipeline/rooms/rooms.py). `?rooms=0` shows the empty shells.
- **Façade, ground floor, street and plants** ([afar.js](src/world/lib/afar.js)): from about 35 m on, whatever is smaller than a pixel goes (chamfers, seams, screws), and so do the faces that nobody on the street can see; that was tested beforehand from 2,300 places ([seen.json](data/site/seen.json); whoever changes one of these models has to run the test again, or its faces are simply all drawn).
- **At levels 2 and 3** the picture has .4 and .28 million corners, and is handed over half-way through, so that the process does not have to keep all of it at once.
- **What it costs.** Textures and models of the opening view take 362 MB instead of 309 on the graphics card (measured): the pictures of the rooms, those for mirrors, more lists of corners. That counts for the page, which may have 2,048 MB, not for the graphics process with its lower limit. A phone loads about 4 MB more before the first picture and 17 MB more after it.

**Mirrors in rooms** (since release 40, [probes.js](src/render/probes.js), [probes.glsl.js](src/render/glsl/probes.glsl.js)). Phones have no live rays. Until release 39 a polished floor or a screen mirrored the windows and the mean colour of the walls. Now every room has one or a few pictures of itself, all around, with distances, taken by the path tracer ([probes.rs](engine/crates/rt-bake/src/probes.rs)); a mirrored ray is followed to the place it really hits, so columns, doors, furniture and windows stand where they belong. That costs 6 MB on the graphics card and usually three look-ups per glossy pixel; the files (.2 to .5 MB a storey) come after the first picture. An office with another fit-out than that of the plan goes without.

**Two pictures** (since release 41, [quick.js](src/render/quick.js)). With release 40 a phone was slow only while the view moved: whoever whipped round in the lobby got 28 to 32 pictures a second on the Mac that we measure with, the house at noon came at 32, the dragged hour at 29, and single pictures took up to 214 ms. A moving picture needs something else than one at rest: nobody sees relief, grain and the last pixel in it, but everybody sees that it comes late. So phones have two:

- **full**, at rest and in slow movements as long as the phone keeps up: every pixel of the canvas, four samples per pixel, the complete shaders.
- **quick**, in fast movements: a short text of the surface shader (about a third of the look-ups, the same light), one sample per pixel with the edges smoothed afterwards, models one step coarser, the shadows of the sun standing still, and between 85 and 50 % of the width of the canvas, whatever the phone manages; it remembers that for outside, an open storey and rooms apart. When a flick runs out and the view only glides on, the full picture is back at once; at rest it is faded in within .14 s.

**The quick picture comes first** (since release 42). Until release 41 a visit began with the full picture, and what the quick one needs was made behind it. So whoever moved the view as soon as the loading screen was gone, or while a storey was still filling up, got slow pictures, every one of them. Now it is the other way round:

- Every thing begins with its short program, which is made in a fraction of the time. While the view moves nothing else is ever made. As long as something in the view has no full program yet, a view at rest is drawn with the short ones, too, but with every pixel of the canvas. Behind such pictures the full programs are made, what is in the view first, and each is drawn once into the corner of a single pixel: only the first draw makes the code for the graphics chip (Metal), and that would be a jolt in the middle of a movement. When nothing in the view lacks one, the full picture takes over.
- Before the loading screen goes, the house is drawn a few times from all around, unseen ([rehearsal.js](src/core/rehearsal.js), `?rehearse=0` leaves it out): the first look from above used to stop Safari four times in a row, for .8 s altogether.
- The country around the house (35 MB for the graphics card, five programs) came a second after the loading screen, in the middle of the first movement. It now has three seconds to be there as well; after that it comes in pieces, like everything else.
- Trees, plants, lamps, traffic lights and the light models of the closed storeys arrive when they arrive, and for each kind the first draw stopped Safari for .1 to .4 s, mostly in the first movement of a visit. Since release 43 the light models stand before the loading screen goes, and one triangle without a size stands in for every kind of batch that comes later ([instancer.js](src/render/instancer.js), [site_traffic.js](src/world/site_traffic.js)): it has the program and the form of vertices of the real ones, so the code for the chip is made with it. And the first two seconds belong to the finger: only after that, and after .7 s of rest each time, full programs are drawn for the first time.

`?first=0` begins with the full picture as before, `?first=2` never gets there (for comparisons).

Nothing else happens while the view moves. What arrives goes to the graphics card in pieces, at most 190 kB per picture instead of up to 5.5 MB ([brake.js](src/core/brake.js)), and preparing it gets one slice of 4 ms per picture ([queue.js](src/world/lib/queue.js)). Until release 42 both got more when pictures were late, so that a slow phone would get its files, too; in a movement that made the next picture late as well. Now only a view at rest does. Drifting clouds and the light volume of the rooms wait. Nobody asks the graphics card for anything that has to be waited for. When the hour is dragged, sun and light follow at once from a table of the day ([day-table.js](src/render/sky/day-table.js), made from the same sky by [bake-day.mjs](src/render/sky/bake-day.mjs)), and sky, clouds and haze are drawn one piece per picture into copies that are shown when they are complete.

And a phone has to be cool when the next movement begins: iOS lowers the clock of a warm graphics chip, down to a third. So a view that nobody has touched for .6 s gets 30 pictures a second, in rooms, where hardly anything moves by itself, 20; a finger that moves wakes it at once.

The first picture of a movement has to wait until the card is through with the ones before it, and at rest those are full ones. Two things make that wait shorter since release 43. When a finger lands on a view at rest, no picture is made until it moves (for 80 ms at most). And on a phone that is slow with full pictures the short programs, with every pixel, draw the first quarter of a second of rest as well: a finger that flicks again and again is back before that.

What a picture costs on GitHub's Mac (Safari 27.2, M1, virtual, 858 × 1865 pixels as on an iPhone 17 Pro), one following the other:

| View | full | quick, .72 of the width |
|---|---|---|
| Lobby | 26 to 30 ms | 10 |
| House at noon | 14 to 21 | 8 |
| House at dusk | 12 to 20 | 7 |
| Open storey at noon, sun shadows drawn anew | 38 | 16 |
| Office | 18 to 23 | 8 |

| Movement (pictures a second / 95 % within, ms / longest, ms) | release 40, canvas 601 × 1306 | release 41, canvas 858 × 1865 | release 42, same canvas | release 43, same canvas |
|---|---|---|---|---|
| Flicks right after the loading screen | not measured | not measured | 39 / 46 / 371 | 51 / 33 / 70 |
| … and pinches | not measured | not measured | 49 / 36 / 40 | 58 / 21 / 25 |
| House at dusk, flicks | 46 / 29 / 214 | 48 / 30 / 284 | 60 / 18 / 30 | 60 / 18 / 34 |
| House at dusk, pinches | 57 / 22 / 130 | 50 / 36 / 127 | 58 / 21 / 31 | 60 / 19 / 27 |
| From one view to the next | 44 / 31 / 93 | 43 / 40 / 60 | 48 / 33 / 65 | 54 / 30 / 51 |
| A storey is opened | 37 / 41 / 166 | 48 / 37 / 136 | 55 / 28 / 48 | 57 / 23 / 41 |
| Three storeys in a hurry | 45 / 30 / 46 | 45 / 40 / 81 | 54 / 26 / 103 | 58 / 25 / 35 |
| Into an office | 43 / 34 / 58 | 48 / 39 / 92 | 50 / 36 / 70 | 51 / 35 / 82 |
| Whipping round in an office | 38 / 33 / 42 | 59 / 19 / 40 | 59 / 18 / 60 | 58 / 20 / 34 |
| Into the lobby | 28 / 50 / 58 | 53 / 35 / 108 | 51 / 26 / 122 | 53 / 25 / 49 |
| Whipping round in the lobby | 32 / 48 / 100 | 58 / 20 / 70 | 58 / 20 / 73 | 60 / 19 / 44 |
| House at noon, flicks | 32 / 53 / 90 | 57 / 24 / 38 | 59 / 19 / 37 | 60 / 19 / 27 |
| House at noon, pinches | 38 / 47 / 90 | 59 / 20 / 26 | 60 / 19 / 22 | 60 / 19 / 20 |
| The hour is dragged | 29 / 73 / 96 | 54 / 32 / 49 | 57 / 26 / 36 | 57 / 25 / 27 |

One run each, on machines that are not equally fast from one hour to the next: a few pictures more or less mean nothing. The longest single picture of a movement is nearly always the first full one after a flight.

**WebGL, and live rays for those who ask.** Phones draw with WebGL2, with stored light and no rays. The live rays ([src/wg](src/wg/README.md)) need WebGPU (Safari from 26.4 on) and take the page from .8 to between 1.0 and 1.4 GB, too near to the point where an iPhone closes it: a real iPhone 17 Pro did so again and again with release 32, which had them on. They have a switch in the quality panel now, and the first visit that breaks off with them turns it back. Macs, where nothing closes the page, draw with WebGPU and rays by themselves (Safari from 26.4 on, Chrome).

| Limit | Value | Source |
|---|---|---|
| Safari, a page on an iPhone | about 1.5 GB recommended; pages were closed at 1.5 GB (iPhone SE 3, iOS 17) and 2 GB (iPhone 17 Pro, iOS 26) | [WebKit 277848](https://bugs.webkit.org/show_bug.cgi?id=277848), [WebKit 264370](https://bugs.webkit.org/show_bug.cgi?id=264370), [Apple forum](https://developer.apple.com/forums/thread/823061) |
| what counts | graphics memory as well: it is assigned to the tab | [WebKit 256703](https://bugs.webkit.org/show_bug.cgi?id=256703) |
| patience of Safari | a call that asks its graphics process for an answer has 15 seconds, then the 3D view is dropped | [WebProcess.cpp](https://github.com/WebKit/WebKit/blob/main/Source/WebKit/WebProcess/WebProcess.cpp) |
| patience of Safari 27.2 with WebGPU | a piece of work must be complete three seconds after it was handed over, otherwise the graphics process ends itself | [Queue.mm](https://github.com/WebKit/WebKit/blob/main/Source/WebGPU/WebGPU/Queue.mm) |
| WebGL: largest texture | 4096 everywhere, 8192 on 98 % | [Web3D Survey](https://web3dsurvey.com/webgl2) |
| WebGL: layers of a texture array, textures in one shader | 512 and 16 everywhere | same |
| WebGPU in Safari: textures and storage buffers per shader stage | 44 each; textures 16,384 wide, 2,048 layers | [HardwareCapabilities.mm](https://github.com/WebKit/WebKit/blob/main/Source/WebGPU/WebGPU/HardwareCapabilities.mm) |
| hardware ray tracing | no browser offers it, WebGPU has no interface for it: our rays are ordinary compute shaders | |
| compressed textures | ASTC on 99.9 % of iPhones and 99.6 % of Android phones, BC7 on 86 % of computers | [Web3D Survey](https://web3dsurvey.com/webgl2/extensions/WEBGL_compressed_texture_astc) |

### Levels

| | 0: with live rays | 1: the start of every phone | 2 | 3 | computer, full version |
|---|---|---|---|---|---|
| Textures of surfaces | 1024 px, 8-fold filter | 512 px | 256 px | 256 px | 1024 px, 8-fold filter |
| Pixels | every pixel of the screen (2.6 million) | up to 1.6 million, four samples each | up to 1.3 million | up to .8 million | every pixel at rest |
| Shadows | 4 cascades of 1536 px, 2048 on the highest steps | 4 of 1024 | 2 of 1024 | 2 of 1024 | 4 of up to 4096 |
| Models | finest for furniture, people and cars; middle for plants and street things | middle | middle | middle | finest |
| Corners of the opening view | as level 1 | .56 million | .4 million | .28 million | not counted |
| People | yes | yes | no | no | yes |
| Distance (city, Carmel) | yes | yes | yes | no | yes |
| Page in Safari, a storey open | 1.0 to 1.4 GB | 717 MB | 619 MB | 483 MB | no limit |
| … of it on the graphics card | | 422 MB | 309 MB | 228 MB | |

Measured on 26 December with release 37 in Safari 27.2 on GitHub's Mac (M1), which draws with the same engine as an iPhone (release 39 needs about the same by calculation: the four samples take what the images in between took); the graphics process of the browser holds another 35 to 60 MB. A walk through the offices of four storeys loads up to 159 MB.

### What takes the memory

An iPhone closes a page at 2,048 MB, graphics included, without a word to it. Three causes were found in Safari and removed on 26 December:

| Cause | Before | Now |
|---|---|---|
| Metal takes what is constant in a triangle from its first corner, WebGL from the last one. For every draw with such a value Safari wrote the list of corners anew into a buffer of its own and kept it. The page now asks for the first corner ([`WEBGL_provoking_vertex`](https://registry.khronos.org/webgl/extensions/WEBGL_provoking_vertex/), [main.js](src/main.js)) | 1,915 MB after three views | 791 MB after eleven |
| Live rays with WebGPU, on by themselves | up to 1,437 MB | off, .7 to .8 GB |
| Textures of 1024 px and every pixel at the start | about 200 MB more (calculated) | 512 px and 1.6 million pixels |
| Corners of a picture, kept by Safari until it is complete (removed with release 40) | 1.41 million, 160 to 180 MB (calculated) | .56 million, 63 to 72 MB (calculated) |

What the parts take, measured by leaving one out at a time: the distance 120 MB, the insides of a storey 40 MB, sky, renderer and interface 430 MB together with the browser itself. Between floors nothing piles up: rooms, furniture and light maps belong to the visited floor and leave with it.

**A visitor in a hurry.** [visit.js](tools/iphone/visit.js) taps a storey, then an office on its plan, "look out of the window", looks around, picks another fit-out, leaves, and goes on to the next storey, each step after 1.2 s, whatever is still loading. Safari on the Mac: nine storeys, no crash, at most 805 MB with the graphics process. Simulated iPhone 17 Pro (iOS 26.5): four storeys and offices, no crash, at most 646 MB.

### When a visit breaks off

Every visit leaves a mark that a normal goodbye takes away ([guard.js](src/core/guard.js)); a phone renews it every second. The mark alone proves nothing, because whoever swipes the browser away leaves one, too. It counts when the same tab is back within twelve seconds (the browser has opened a closed page again) or when the 3D view was lost on the screen. The start right after that waits for a second and a half and takes the lightest level (3) at once: Safari opens a closed page again by itself only once, so that start has to hold. The visits after it get level 2, unless that was the one that broke off. If only the 3D view is lost, the page starts again by itself, at level 3 twice in a quarter of an hour, then it asks. If level 3 breaks off, too, nothing is loaded any more: a still picture, a sentence that says what the page was doing, and a button that tries once more. The last visits stand below it in small print (release, level, seconds, pictures a second, what happened), and in the quality panel: one picture of the screen is a complete report.

Where nothing can be remembered (storage blocked, page inside another page) a phone begins at level 2. A level stays for 30 days, or until a new release needs less; "Medium" in the quality menu goes back one step at a time. When the phone refuses a new 3D view after a crash, the page tries for about half a minute, always at the lightest level, then it offers a button. A page that is hidden for a minute gives the memory of the graphics card back, and starts again with the same view as soon as somebody looks.

If the connection breaks off during the start, the page says so, asks with growing pauses whether it is back, fetches every file of the program once more as plain data (Safari hands a remembered failure of a preloaded file to the next page, too), and starts again, three times at most; then there is a button. ([index.html](index.html), tests: [lost.mjs](src/core/test/lost.mjs), [lost_webkit.mjs](src/core/test/lost_webkit.mjs)) The names of all files change with their content, so that a browser never mixes two releases from its cache.

### Speed

**Quality finds its place by itself.** With WebGL a phone keeps one size of the canvas and one set of models. What it learns (since release 41, [quick.js](src/render/quick.js)): whether slow movements may keep the full picture (when its pictures take longer than 19.5 ms on average, that place is drawn the quick way for 20 s, every further time twice as long, up to 160 s; while files arrive, only when they take longer than 31 ms, for four seconds), and how many pixels the quick picture may have (85, 72, 60 or 50 % of the width: a step down as soon as pictures take more than 20 ms, two steps above 30 ms, one up after 40 good ones; of the last eight the two longest are left out, because a file or another window makes single long ones, too many pixels make all of them longer). In low power mode, where iOS allows 30 pictures a second, the limits are about twice as high. Only when half of the width is still too much, and fewer than about 23 moving pictures a second hold, does the canvas itself become smaller, once, until the end of the visit. "Economy" takes the smaller one from the start. With WebGPU a phone starts with rays for smooth mirrors and climbs within about ten seconds as far as it holds (denser rays, finer models); going down, rays give way first, pixels last.

Measured in Safari 27.2 on GitHub's Mac (M1, virtual, 3 cores), at the full resolution of an iPhone 17 Pro (1206 × 2142). A real iPhone was not available; the graphics of the 17 Pro are about as fast as an M2.

| View, ms per picture | 25 December, first phone version | 26 December, WebGPU with live rays, level 0 | on average a picture every |
|---|---|---|---|
| corner at dusk | 155 | 36 | 31 ms |
| lobby | 215 | 49 | 45 ms |
| floor 4, opened and furnished | 295 | 56 | 47 ms |

| Start in the same Safari | first visit | second visit |
|---|---|---|
| WebGPU | 25 to 39 s | 8 to 10 s (nine in a row) |
| WebGL | 28 s | not measured |

The first visit is long because Safari builds every shader once; afterwards it keeps them. For about 15 s after the first opening the rest is built, and pictures come slowly meanwhile. That is measured on a virtual Mac with 3 cores; a phone builds shaders beside the drawing, but by how much that helps is not known.

Where the time of a picture goes (lobby, WebGL, same Mac, the part left out each time): surfaces 41 of 53 ms, of these textures 11, shadow of the sun 9, mirror images 7, tiles and grain 4, stored light 5. The live rays of a whole picture take 1.7 ms at rest and 3.0 ms moving on the usual level, 4.4 and 6.0 on the highest. Since release 32 the parts of the picture that do not change pause, which takes about half of the time at rest away or more: .5 and .6 ms for the front of the house and the lobby instead of 1.2 and 1.5 (Chrome on the same kind of Mac; in Safari .6 instead of 1.2 for the front of the house).

Why the surfaces cost several times what their arithmetic alone would: their shader is longer than the memory that the chip has for instructions ([12 KB on an M1](https://github.com/philipturner/metal-benchmarks), the shader has 36). Measured on the same kind of Mac, a program with texture look-ups keeps its speed up to about 16 KB; at 32 KB every step takes three times as long, at 64 KB ten times. Cut in two, material in one pass and light in the next, it should be clearly faster. That is the largest lever left, and it is not done.

**How far it can go.** Milliseconds per picture on the same Mac at the same resolution. The limits are estimates from the throughput of the chip and from the parts measured above, not measurements.

| Heavy part | first phone version | now | limit | how |
|---|---|---|---|---|
| surfaces of the scene | 75–151 | 13–35 | 8–20 | 16-bit arithmetic ([twice as fast on the A19 Pro according to Apple](https://morethanmoore.substack.com/p/apple-announces-a19-and-a19-pro-socs), [about 70 % more in an independent test](https://forums.macrumors.com/threads/apple-silicon-mac-chips.2471322/page-2)), the shader cut in two so that each half fits the chip's memory for instructions, light once per visible pixel, mirror images of rooms by rays only |
| live rays | none | 1.7 at rest, 3.0 moving | 1–2 | parts of the picture that do not change pause |
| smoothing of edges | 9–15 | 5–12 | 2–3 | compute shader, last picture kept in a cheaper form |
| glare, final colours | 3–18 | 1–6 | under 1 | colour table instead of a formula |
| JavaScript of the page | 3–7 | 3–7 | about 2 | fewer and larger calls to the graphics card |
| memory | 2.1 GB (WebGL) | .8 GB (WebGL), 1.0 to 1.4 GB (WebGPU with rays) | about .5 GB | light and textures of the visible storeys only |
| first start | 57–70 s | 25 s | 5–10 s | fewer and shorter shaders, sky of the opening hour as a file |

Rust does what a processor is good at: it builds the ray hierarchies, unpacks light, sorts out what is not visible. The rays themselves stay on the graphics chip. In WebAssembly one thread follows about 1.2 million rays a second, the graphics chip of that Mac 88 to 108 million.

## Weak computers

Graphics inside a processor cannot draw the full version: on an Apple M1 it made 2 to 6 pictures a second. Such computers, and for now every Mac, start with the fast version, which is that of the phones with the canvas of a computer: only the visited floor is furnished, and only Macs that draw with WebGPU have rays, those of the phones. It is decided before anything is loaded ([version.js](src/core/version.js)): by the name of the graphics card, and where the browser hides it by a measurement, a few hundredths of a second on a strong card, at most a fifth of a second. The weakest that start with the full version are the RTX 3050 of a laptop, the Radeon RX 6500M and the Arc A370M. If one of them turns out to be too slow after all (fewer than 20 pictures a second on the lowest step, for five seconds), the page starts again once as the fast version, with the same view, and keeps to it for 30 days; the same if the 3D view is lost before the first picture or within a minute after it. It never goes back by itself; the quality menu offers the other version.

For tests: `?lean=0` full version, `?lean=1` as on a phone, `?lean=2` as on a weak computer, `?card=NAME` pretends a graphics card. A browser that draws without a graphics card (test machines) gets the fast version unless the address says `lean=0`.

## What is in here

| Folder | Content |
|---|---|
| `src/core`, `src/main.js` | start, state, quality levels, loading |
| `src/render` | frame pipeline, material system, instancing, sky, glass ([README](src/render/README.md)) |
| `src/rt`, `engine` | ray tracing in the page, the Rust engine ([README](engine/README.md)) |
| `src/world` | building, interiors, surroundings, far view |
| `src/ui`, `src/nav` | interface (Hebrew, English), camera, walking, tours |
| `data` | plans, levels, layouts, lights, materials, survey, gaps, credits |
| `pipeline` | the scripts that produce every model and texture |
| `qa`, `tools` | checks against the plans and pictures; packing, screenshots |

`CONTRACT.md` is the technical reference: coordinate frame, units, file formats, interfaces.

## How exact is it

- Floors 1 to 5 and the typical floor 6-10 are digitised from the brochure plans, then built from these numbers. The walls of the finished models stand within 3 mm of them (cut at 1.2 m on every floor).
- Every printed dimension was compared with the model. 19 of the 250 are measured to another edge than the one modelled; they agree once that is taken into account.

| Floor | Printed dimensions | Largest difference | Second person checked it |
|---|---|---|---|
| 1 | none (taken directly from the vector drawing) | | yes |
| 2 | 63 | 2.9 cm | yes |
| 3 | 61 | 2.5 cm | yes |
| 4 (latest division, 11 offices) | 55 | 0.8 cm | yes |
| 5 | 71 | 0.9 cm | yes |
| 6-10 | none (measured in the drawing) | 3.1 cm; office areas within 1.1 % of the printed ones | yes |

- The check of floor 3 was the most thorough: 298 distances between walls, measured again in the drawing, differ from the model by 0.6 cm on average and 2.6 cm at most. It found one fault, a 5 cm step in the wall of the men's toilet that the drawing does not have; it is corrected in the data of floors 3, 4 and 5.
- The floors were also checked against each other (`python3 pipeline/plan/stack_check.py`): lift shafts, stairs and shafts stand exactly above each other from the ground floor to the roof, and every column stands on the one below. The columns become thinner on the way up, as printed (1.30 m to 0.90 m, 1.70 m to 1.30 m). Two places differ between the pages of the brochure and are built as drawn: two columns near the short facade move by 0.20 m between floors 4 and 5, and the plan of floor 4 leaves out one wall beside the second staircase.
- Heights were never published. They are measured in the architect's pictures after solving the cameras: 3.80 m per office floor (about 90 % sure), 6.90 m for the ground floor (about 85 % sure).
- The position on the map comes from the concrete cores on the 2026 aerial photo, good to about 0.12 m.
- Light: the map of each storey is .93 to 1.04 of the path traced light (10:30: 1.00 to 1.04, 17:00: .93 to 1.00, lamps .97 to .98).
- Roads, kerbs, markings, fences, trees and neighbours were surveyed on the 2026 aerial photo and on aerial panoramas from 2023. Cars, buses and the 60 people are own models and placed freely.

## What the published material does not contain

| Missing | What the model shows instead |
|---|---|
| Plan of the ground floor, lobby and shops | built from the pictures on brochure pages 11 to 14 and the lines of the floors above |
| Plan of the roof | built from the pictures on pages 4 and 5 |
| Car park: levels, entrance, ramp | a two-lane ramp at the rear corner, where the 2026 aerial photo shows a lane into the pit (own proposal); the parking levels are not modelled |
| Sections, ceiling heights, material specification | assumed: 2.95 m clear height in the offices, finishes after the pictures |
| Dimensions on floors 1 and 6 to 10 | scaled from the drawings, checked against the printed areas |
| Furniture and office numbers on floor 1 | own proposal |
| Separate plans for floors 6 to 10 | one plan is printed for all five; they get the same division and furniture, but floors 7 to 10 have other colours, and part of their open shelves are closed cabinets |

Contradictions in the material, and what the model follows: the pictures show 9 office floors, plans and text 10 (plans). The text names 7 lifts, the typical floor has 5 (plans). The north arrow of the brochure is wrong (map). The pictures draw the plot about 3 m longer than it is (survey). They also disagree on the roof over the topmost street balcony, which is in no plan: four show its front 15 to 30 cm behind the façade line, two about a metre further back (the four).

Every single assumption, with its confidence, is in `data/gaps.json` and in the application under "About the model".

## Known gaps

What is simplified or could not be checked, most visible first.

| Where | What | How much |
|---|---|---|
| Speed | frame rates are measured on Macs with an M1 only (virtual machines of GitHub), not on a real iPhone and not on a strong graphics card. An iPhone that has become warm lowers the clock of its graphics chip: [others](https://github.com/seedds/nxnative/issues/142) saw the same picture take 7 to 9 ms at first and 21 to 25 after 15 to 40 s on a 17 Pro Max. An open storey seen from outside may then fall below 30 pictures a second (by calculation) | the performance test is in the quality menu; one run on the device answers it |
| Phone | measured in Safari on a virtual Mac and on a simulated iPhone, **not on a real one**. There the page was closed again and again (iPhone 17 Pro, 26 December: release 32 with live rays, release 37 even at its lightest level). What was found on the Mac is removed ([memory](#what-takes-the-memory)), release 39 does without everything that an ordinary 3D page does not have either, and release 40 draws two fifths of the corners. With release 40 the user of that phone reported "much better", but fewer than 30 pictures a second in sudden movements; release 41 is made for those | Safari on the Mac: 805 MB at most on the way through nine storeys, limit of an iPhone 2,048. The page itself tells where a visit broke off (small print below the still picture, quality panel) |
| Closed storeys on phones | pictures of the furniture that the plan shows: no people, no fit-out that the visitor has picked, and no opened doors | seen from outside only |
| Mirrors in rooms on phones | what stands right in front of a mirroring surface is missing in it; by day the streaks of the windows on polished floors are weaker than path traced; three small light or dark marks remain at the reception desk in the evening | |
| Offices with another layout | the light on walls and ceiling is computed for the furniture that is drawn in the plan; a room that is switched to another layout keeps it. On computers live rays replace it when the view rests, on phones it stays | brightness against a traced picture of the new room: executive .87 to .92, clinic .85 to .87, open plan .67 to .75, studio .64 to .80, empty shell .47 to .53 |
| Outside by day | walls in the shade and balcony floors under open sky are darker than the path traced reference | walls 10 to 20 %, balcony floors 15 to 50 % |
| Photo mode | light of the sky at blue hour weaker than in the live picture | about a third of it at 19:27 |
| Glass by day | the brochure shows bright clouds in the façade; computed glass under a clear sky is darker, and only part of the difference is made up | about half way to the brochure's brightness |
| Mirror images | rays meet coarser copies of the models; stairwells have baked light only; plants and stairs outside are 1.4 to 2.3 times too bright in mirrors | median difference from the path tracer with live rays / without: lobby 10:30 22 / 46 %, 17:00 17 / 49 %, 20:30 21 / 23 %, lift 31 / 42 % |
| Evening | rooms at blue hour are drawn up to 2.5 times brighter than their lamps are, like the brochure does; the sky has a graduated filter; the hill in the haze has almost no contrast; roller blinds seen from inside are about 1.5 times too bright | |
| Cars | headlamps light the road only, not walls or people; bus type and livery are assumed | |
| Very near | textures get soft from less than about 40 cm; cars, the 60 people and plants are models for a distance of a metre and more | |
| Movement | no motion blur | |
| Windows | the first start of the full version takes longer there, because Microsoft's compiler needs seconds for every large shader; the next ones use the browser's store | on a Windows machine of GitHub (4 cores, no graphics card) the first picture came after 44.5 s, before December 26 after 135 s, and the live rays after three and a half minutes; not run on a Windows computer with a graphics card |
| Light maps | grid of 3 to 6 cm in rooms, 10 to 25 cm outside: fine shadow lines of small things come from the live rays, not from the map | |
| Surroundings | two plants (prickly pear, banana) stand in as related kinds; leaves are flat and of one green from less than a metre; people read as computer figures from about three metres; the city buses of the 2023 panorama are left out; parking levels are not modelled | |

## Sources and licences

Brochure, project website, aerial photo and panoramas were used to look at and to measure; none of their pictures is in this repository. Models and most textures are own work. Third-party parts: OpenStreetMap (ODbL), Copernicus elevation and Sentinel-2 data, CC0 textures, open fonts (SIL OFL), three.js (MIT). The full list is in `data/credits.json`.

All plans, pictures and dimensions are for illustration only.
