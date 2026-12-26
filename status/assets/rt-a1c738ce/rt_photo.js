let wasm;

const cachedTextDecoder = (typeof TextDecoder !== 'undefined' ? new TextDecoder('utf-8', { ignoreBOM: true, fatal: true }) : { decode: () => { throw Error('TextDecoder not available') } } );

if (typeof TextDecoder !== 'undefined') { cachedTextDecoder.decode(); };

let cachedUint8ArrayMemory0 = null;

function getUint8ArrayMemory0() {
    if (cachedUint8ArrayMemory0 === null || cachedUint8ArrayMemory0.byteLength === 0) {
        cachedUint8ArrayMemory0 = new Uint8Array(wasm.memory.buffer);
    }
    return cachedUint8ArrayMemory0;
}

function getStringFromWasm0(ptr, len) {
    ptr = ptr >>> 0;
    return cachedTextDecoder.decode(getUint8ArrayMemory0().subarray(ptr, ptr + len));
}

let cachedFloat32ArrayMemory0 = null;

function getFloat32ArrayMemory0() {
    if (cachedFloat32ArrayMemory0 === null || cachedFloat32ArrayMemory0.byteLength === 0) {
        cachedFloat32ArrayMemory0 = new Float32Array(wasm.memory.buffer);
    }
    return cachedFloat32ArrayMemory0;
}

let WASM_VECTOR_LEN = 0;

function passArrayF32ToWasm0(arg, malloc) {
    const ptr = malloc(arg.length * 4, 4) >>> 0;
    getFloat32ArrayMemory0().set(arg, ptr / 4);
    WASM_VECTOR_LEN = arg.length;
    return ptr;
}

function getArrayF32FromWasm0(ptr, len) {
    ptr = ptr >>> 0;
    return getFloat32ArrayMemory0().subarray(ptr / 4, ptr / 4 + len);
}

let cachedUint32ArrayMemory0 = null;

function getUint32ArrayMemory0() {
    if (cachedUint32ArrayMemory0 === null || cachedUint32ArrayMemory0.byteLength === 0) {
        cachedUint32ArrayMemory0 = new Uint32Array(wasm.memory.buffer);
    }
    return cachedUint32ArrayMemory0;
}

function passArray32ToWasm0(arg, malloc) {
    const ptr = malloc(arg.length * 4, 4) >>> 0;
    getUint32ArrayMemory0().set(arg, ptr / 4);
    WASM_VECTOR_LEN = arg.length;
    return ptr;
}

function getArrayU32FromWasm0(ptr, len) {
    ptr = ptr >>> 0;
    return getUint32ArrayMemory0().subarray(ptr / 4, ptr / 4 + len);
}

let cachedUint16ArrayMemory0 = null;

function getUint16ArrayMemory0() {
    if (cachedUint16ArrayMemory0 === null || cachedUint16ArrayMemory0.byteLength === 0) {
        cachedUint16ArrayMemory0 = new Uint16Array(wasm.memory.buffer);
    }
    return cachedUint16ArrayMemory0;
}

function passArray16ToWasm0(arg, malloc) {
    const ptr = malloc(arg.length * 2, 2) >>> 0;
    getUint16ArrayMemory0().set(arg, ptr / 2);
    WASM_VECTOR_LEN = arg.length;
    return ptr;
}

function passArray8ToWasm0(arg, malloc) {
    const ptr = malloc(arg.length * 1, 1) >>> 0;
    getUint8ArrayMemory0().set(arg, ptr / 1);
    WASM_VECTOR_LEN = arg.length;
    return ptr;
}

function takeFromExternrefTable0(idx) {
    const value = wasm.__wbindgen_export_0.get(idx);
    wasm.__externref_table_dealloc(idx);
    return value;
}

const cachedTextEncoder = (typeof TextEncoder !== 'undefined' ? new TextEncoder('utf-8') : { encode: () => { throw Error('TextEncoder not available') } } );

const encodeString = (typeof cachedTextEncoder.encodeInto === 'function'
    ? function (arg, view) {
    return cachedTextEncoder.encodeInto(arg, view);
}
    : function (arg, view) {
    const buf = cachedTextEncoder.encode(arg);
    view.set(buf);
    return {
        read: arg.length,
        written: buf.length
    };
});

function passStringToWasm0(arg, malloc, realloc) {

    if (realloc === undefined) {
        const buf = cachedTextEncoder.encode(arg);
        const ptr = malloc(buf.length, 1) >>> 0;
        getUint8ArrayMemory0().subarray(ptr, ptr + buf.length).set(buf);
        WASM_VECTOR_LEN = buf.length;
        return ptr;
    }

    let len = arg.length;
    let ptr = malloc(len, 1) >>> 0;

    const mem = getUint8ArrayMemory0();

    let offset = 0;

    for (; offset < len; offset++) {
        const code = arg.charCodeAt(offset);
        if (code > 0x7F) break;
        mem[ptr + offset] = code;
    }

    if (offset !== len) {
        if (offset !== 0) {
            arg = arg.slice(offset);
        }
        ptr = realloc(ptr, len, len = offset + arg.length * 3, 1) >>> 0;
        const view = getUint8ArrayMemory0().subarray(ptr + offset, ptr + len);
        const ret = encodeString(arg, view);

        offset += ret.written;
        ptr = realloc(ptr, len, offset, 1) >>> 0;
    }

    WASM_VECTOR_LEN = offset;
    return ptr;
}

function getArrayU8FromWasm0(ptr, len) {
    ptr = ptr >>> 0;
    return getUint8ArrayMemory0().subarray(ptr / 1, ptr / 1 + len);
}

let cachedFloat64ArrayMemory0 = null;

function getFloat64ArrayMemory0() {
    if (cachedFloat64ArrayMemory0 === null || cachedFloat64ArrayMemory0.byteLength === 0) {
        cachedFloat64ArrayMemory0 = new Float64Array(wasm.memory.buffer);
    }
    return cachedFloat64ArrayMemory0;
}

function getArrayF64FromWasm0(ptr, len) {
    ptr = ptr >>> 0;
    return getFloat64ArrayMemory0().subarray(ptr / 8, ptr / 8 + len);
}

const BenchFinalization = (typeof FinalizationRegistry === 'undefined')
    ? { register: () => {}, unregister: () => {} }
    : new FinalizationRegistry(ptr => wasm.__wbg_bench_free(ptr >>> 0, 1));
/**
 * Same scene and rays as `rt-bake bench`
 */
export class Bench {

    __destroy_into_raw() {
        const ptr = this.__wbg_ptr;
        this.__wbg_ptr = 0;
        BenchFinalization.unregister(this);
        return ptr;
    }

    free() {
        const ptr = this.__destroy_into_raw();
        wasm.__wbg_bench_free(ptr, 0);
    }
    constructor() {
        const ret = wasm.bench_new();
        this.__wbg_ptr = ret >>> 0;
        BenchFinalization.register(this, this.__wbg_ptr, this);
        return this;
    }
    /**
     * Trace a whole set; returns the number of rays that hit something
     * @param {number} set
     * @returns {number}
     */
    run(set) {
        const ret = wasm.bench_run(this.__wbg_ptr, set);
        return ret >>> 0;
    }
    /**
     * 0 = primary, 1 = incoherent, 2 = shadow
     * @param {number} set
     * @returns {number}
     */
    count(set) {
        const ret = wasm.bench_count(this.__wbg_ptr, set);
        return ret >>> 0;
    }
    /**
     * @returns {number}
     */
    triangles() {
        const ret = wasm.bench_triangles(this.__wbg_ptr);
        return ret >>> 0;
    }
}

const RtBuilderFinalization = (typeof FinalizationRegistry === 'undefined')
    ? { register: () => {}, unregister: () => {} }
    : new FinalizationRegistry(ptr => wasm.__wbg_rtbuilder_free(ptr >>> 0, 1));

export class RtBuilder {

    __destroy_into_raw() {
        const ptr = this.__wbg_ptr;
        this.__wbg_ptr = 0;
        RtBuilderFinalization.unregister(this);
        return ptr;
    }

    free() {
        const ptr = this.__destroy_into_raw();
        wasm.__wbg_rtbuilder_free(ptr, 0);
    }
    /**
     * Attributes per vertex, empty = absent. `matrix`: 16 numbers as in three.js, or empty. `material`: row if `mat` is empty. Rows + 32768: `uv` is the
     * place in the lightmap. Returns the number of the first triangle.
     * @param {Float32Array} p
     * @param {Uint32Array} tri
     * @param {Uint16Array} mat
     * @param {Float32Array} uv
     * @param {Uint8Array} tint
     * @param {Uint16Array} office
     * @param {Float32Array} matrix
     * @param {number} material
     * @returns {number}
     */
    add(p, tri, mat, uv, tint, office, matrix, material) {
        const ptr0 = passArrayF32ToWasm0(p, wasm.__wbindgen_malloc);
        const len0 = WASM_VECTOR_LEN;
        const ptr1 = passArray32ToWasm0(tri, wasm.__wbindgen_malloc);
        const len1 = WASM_VECTOR_LEN;
        const ptr2 = passArray16ToWasm0(mat, wasm.__wbindgen_malloc);
        const len2 = WASM_VECTOR_LEN;
        const ptr3 = passArrayF32ToWasm0(uv, wasm.__wbindgen_malloc);
        const len3 = WASM_VECTOR_LEN;
        const ptr4 = passArray8ToWasm0(tint, wasm.__wbindgen_malloc);
        const len4 = WASM_VECTOR_LEN;
        const ptr5 = passArray16ToWasm0(office, wasm.__wbindgen_malloc);
        const len5 = WASM_VECTOR_LEN;
        const ptr6 = passArrayF32ToWasm0(matrix, wasm.__wbindgen_malloc);
        const len6 = WASM_VECTOR_LEN;
        const ret = wasm.rtbuilder_add(this.__wbg_ptr, ptr0, len0, ptr1, len1, ptr2, len2, ptr3, len3, ptr4, len4, ptr5, len5, ptr6, len6, material);
        return ret >>> 0;
    }
    /**
     * Per material row: 1 two-sided, 2 foliage, 4 glass, 8 uv is 0..1, 32 lamp (shadow rays pass through 4 and 32), 128 leave out
     * @param {Uint8Array} flags
     */
    constructor(flags) {
        const ptr0 = passArray8ToWasm0(flags, wasm.__wbindgen_malloc);
        const len0 = WASM_VECTOR_LEN;
        const ret = wasm.rtbuilder_new(ptr0, len0);
        this.__wbg_ptr = ret >>> 0;
        RtBuilderFinalization.register(this, this.__wbg_ptr, this);
        return this;
    }
    /**
     * Hierarchy of everything added so far, which is forgotten afterwards. `grid`: centre and half size of the world grid (static geometry) or empty.
     * @param {Float32Array} grid
     * @param {number} split
     * @param {number} passes
     * @returns {Uint32Array}
     */
    build(grid, split, passes) {
        const ptr0 = passArrayF32ToWasm0(grid, wasm.__wbindgen_malloc);
        const len0 = WASM_VECTOR_LEN;
        const ret = wasm.rtbuilder_build(this.__wbg_ptr, ptr0, len0, split, passes);
        var v2 = getArrayU32FromWasm0(ret[0], ret[1]).slice();
        wasm.__wbindgen_free(ret[0], ret[1] * 4, 4);
        return v2;
    }
}

const RtLightsFinalization = (typeof FinalizationRegistry === 'undefined')
    ? { register: () => {}, unregister: () => {} }
    : new FinalizationRegistry(ptr => wasm.__wbg_rtlights_free(ptr >>> 0, 1));
/**
 * Luminaires of a floor as lights (lights.rs)
 */
export class RtLights {

    __destroy_into_raw() {
        const ptr = this.__wbg_ptr;
        this.__wbg_ptr = 0;
        RtLightsFinalization.unregister(this);
        return ptr;
    }

    free() {
        const ptr = this.__destroy_into_raw();
        wasm.__wbg_rtlights_free(ptr, 0);
    }
    /**
     * Per glowing material: row, knits r g b, group of lamps, exponent of the beam (1 = even)
     * @param {Float32Array} rows
     */
    constructor(rows) {
        const ptr0 = passArrayF32ToWasm0(rows, wasm.__wbindgen_malloc);
        const len0 = WASM_VECTOR_LEN;
        const ret = wasm.rtlights_new(ptr0, len0);
        this.__wbg_ptr = ret >>> 0;
        RtLightsFinalization.register(this, this.__wbg_ptr, this);
        return this;
    }
    /**
     * 19 numbers per light of the floor, for checks: place, axis, direction, half axes, radiance, beam, side, shape, group, office
     * @returns {Float32Array}
     */
    list() {
        const ret = wasm.rtlights_list(this.__wbg_ptr);
        var v1 = getArrayF32FromWasm0(ret[0], ret[1]).slice();
        wasm.__wbindgen_free(ret[0], ret[1] * 4, 4);
        return v1;
    }
    /**
     * Illuminance of light `i` at a point without anything in between, for checks
     * @param {number} i
     * @param {number} x
     * @param {number} y
     * @param {number} z
     * @param {number} nx
     * @param {number} ny
     * @param {number} nz
     * @returns {Float32Array}
     */
    guess(i, x, y, z, nx, ny, nz) {
        const ret = wasm.rtlights_guess(this.__wbg_ptr, i, x, y, z, nx, ny, nz);
        var v1 = getArrayF32FromWasm0(ret[0], ret[1]).slice();
        wasm.__wbindgen_free(ret[0], ret[1] * 4, 4);
        return v1;
    }
    /**
     * `copies`: 9 numbers each = thing, x, y above the floor, z, yaw (rad), scale x y z, office (below 0: as in the mesh, and -1 - k = k more). `here`: office per square of 2 m,
     * `nx` in a row, 255 = outside. `room`: result of RtBuilder.build for the floor, or empty
     * @param {Float32Array} copies
     * @param {Uint8Array} here
     * @param {number} nx
     * @param {Uint32Array} room
     */
    place(copies, here, nx, room) {
        const ptr0 = passArrayF32ToWasm0(copies, wasm.__wbindgen_malloc);
        const len0 = WASM_VECTOR_LEN;
        const ptr1 = passArray8ToWasm0(here, wasm.__wbindgen_malloc);
        const len1 = WASM_VECTOR_LEN;
        const ptr2 = passArray32ToWasm0(room, wasm.__wbindgen_malloc);
        const len2 = WASM_VECTOR_LEN;
        wasm.rtlights_place(this.__wbg_ptr, ptr0, len0, ptr1, len1, nx, ptr2, len2);
    }
    /**
     * Cells for the texture with the header of a hierarchy; `dim`: r g b and dimmer per office for lamps of the group `office`. Word 14 = number of lights
     * @param {Float32Array} dim
     * @param {number} office
     * @returns {Uint32Array}
     */
    table(dim, office) {
        const ptr0 = passArrayF32ToWasm0(dim, wasm.__wbindgen_malloc);
        const len0 = WASM_VECTOR_LEN;
        const ret = wasm.rtlights_table(this.__wbg_ptr, ptr0, len0, office);
        var v2 = getArrayU32FromWasm0(ret[0], ret[1]).slice();
        wasm.__wbindgen_free(ret[0], ret[1] * 4, 4);
        return v2;
    }
    /**
     * Adds the lights of a mesh to thing `id`. `mat`, `office`: per vertex or empty (`material` for all). Result: per vertex 1 = its glow is in the list; empty = no light
     * @param {number} id
     * @param {Float32Array} p
     * @param {Uint32Array} tri
     * @param {Uint16Array} mat
     * @param {Uint16Array} office
     * @param {number} material
     * @returns {Uint8Array}
     */
    thing(id, p, tri, mat, office, material) {
        const ptr0 = passArrayF32ToWasm0(p, wasm.__wbindgen_malloc);
        const len0 = WASM_VECTOR_LEN;
        const ptr1 = passArray32ToWasm0(tri, wasm.__wbindgen_malloc);
        const len1 = WASM_VECTOR_LEN;
        const ptr2 = passArray16ToWasm0(mat, wasm.__wbindgen_malloc);
        const len2 = WASM_VECTOR_LEN;
        const ptr3 = passArray16ToWasm0(office, wasm.__wbindgen_malloc);
        const len3 = WASM_VECTOR_LEN;
        const ret = wasm.rtlights_thing(this.__wbg_ptr, id, ptr0, len0, ptr1, len1, ptr2, len2, ptr3, len3, material);
        var v5 = getArrayU8FromWasm0(ret[0], ret[1]).slice();
        wasm.__wbindgen_free(ret[0], ret[1] * 1, 1);
        return v5;
    }
    /**
     * @param {number} id
     */
    forget(id) {
        wasm.rtlights_forget(this.__wbg_ptr, id);
    }
    /**
     * the table again, after materials were added
     * @param {Float32Array} rows
     */
    materials(rows) {
        const ptr0 = passArrayF32ToWasm0(rows, wasm.__wbindgen_malloc);
        const len0 = WASM_VECTOR_LEN;
        wasm.rtlights_materials(this.__wbg_ptr, ptr0, len0);
    }
}

const RtSceneFinalization = (typeof FinalizationRegistry === 'undefined')
    ? { register: () => {}, unregister: () => {} }
    : new FinalizationRegistry(ptr => wasm.__wbg_rtscene_free(ptr >>> 0, 1));

export class RtScene {

    __destroy_into_raw() {
        const ptr = this.__wbg_ptr;
        this.__wbg_ptr = 0;
        RtSceneFinalization.unregister(this);
        return ptr;
    }

    free() {
        const ptr = this.__destroy_into_raw();
        wasm.__wbg_rtscene_free(ptr, 0);
    }
    /**
     * @returns {number}
     */
    free_cells() {
        const ret = wasm.rtscene_free_cells(this.__wbg_ptr);
        return ret >>> 0;
    }
    /**
     * 6 numbers per item: item, x, y, z, yaw, scale
     * @param {Float32Array} list
     */
    move_items(list) {
        const ptr0 = passArrayF32ToWasm0(list, wasm.__wbindgen_malloc);
        const len0 = WASM_VECTOR_LEN;
        wasm.rtscene_move_items(this.__wbg_ptr, ptr0, len0);
    }
    /**
     * @param {number} x0
     * @param {number} z0
     * @param {number} step
     * @param {number} nx
     * @param {number} nz
     * @param {Float32Array} y
     */
    set_ground(x0, z0, step, nx, nz, y) {
        const ptr0 = passArrayF32ToWasm0(y, wasm.__wbindgen_malloc);
        const len0 = WASM_VECTOR_LEN;
        wasm.rtscene_set_ground(this.__wbg_ptr, x0, z0, step, nx, nz, ptr0, len0);
    }
    /**
     * For checks: rays as origin, direction, tmax; per ray t, pair cell * 2 + triangle, instance cell (both -1 = none), nodes, pairs, instances, stack
     * @param {Float32Array} rays
     * @param {boolean} any
     * @returns {Float32Array}
     */
    trace_many(rays, any) {
        const ptr0 = passArrayF32ToWasm0(rays, wasm.__wbindgen_malloc);
        const len0 = WASM_VECTOR_LEN;
        const ret = wasm.rtscene_trace_many(this.__wbg_ptr, ptr0, len0, any);
        var v2 = getArrayF32FromWasm0(ret[0], ret[1]).slice();
        wasm.__wbindgen_free(ret[0], ret[1] * 4, 4);
        return v2;
    }
    /**
     * Keep the first row free for tables of the page; call it before anything is placed
     */
    reserve_table() {
        wasm.rtscene_reserve_table(this.__wbg_ptr);
    }
    /**
     * Centre and half size of the world grid; `rows` of 1024 cells
     * @param {number} x
     * @param {number} y
     * @param {number} z
     * @param {number} half
     * @param {number} rows
     */
    constructor(x, y, z, half, rows) {
        const ret = wasm.rtscene_new(x, y, z, half, rows);
        this.__wbg_ptr = ret >>> 0;
        RtSceneFinalization.register(this, this.__wbg_ptr, this);
        return this;
    }
    /**
     * Cells `from ..` with their second words and source triangles
     * @param {number} id
     * @param {number} from
     * @param {Uint32Array} cells
     * @param {Uint32Array} attr
     * @param {Uint32Array} src
     */
    fill(id, from, cells, attr, src) {
        const ptr0 = passArray32ToWasm0(cells, wasm.__wbindgen_malloc);
        const len0 = WASM_VECTOR_LEN;
        const ptr1 = passArray32ToWasm0(attr, wasm.__wbindgen_malloc);
        const len1 = WASM_VECTOR_LEN;
        const ptr2 = passArray32ToWasm0(src, wasm.__wbindgen_malloc);
        const len2 = WASM_VECTOR_LEN;
        wasm.rtscene_fill(this.__wbg_ptr, id, from, ptr0, len0, ptr1, len1, ptr2, len2);
    }
    /**
     * Origin and units per metre, for the uniform
     * @returns {Float32Array}
     */
    grid() {
        const ret = wasm.rtscene_grid(this.__wbg_ptr);
        var v1 = getArrayF32FromWasm0(ret[0], ret[1]).slice();
        wasm.__wbindgen_free(ret[0], ret[1] * 4, 4);
        return v1;
    }
    /**
     * @param {number} rows
     */
    grow(rows) {
        wasm.rtscene_grow(this.__wbg_ptr, rows);
    }
    /**
     * Nearest surface along a ray (unit direction): t, normal, item (-1 static, -2 ground), source triangle, office word, material row. Empty = nothing.
     * @param {number} ox
     * @param {number} oy
     * @param {number} oz
     * @param {number} dx
     * @param {number} dy
     * @param {number} dz
     * @param {number} tmax
     * @returns {Float32Array}
     */
    pick(ox, oy, oz, dx, dy, dz, tmax) {
        const ret = wasm.rtscene_pick(this.__wbg_ptr, ox, oy, oz, dx, dy, dz, tmax);
        var v1 = getArrayF32FromWasm0(ret[0], ret[1]).slice();
        wasm.__wbindgen_free(ret[0], ret[1] * 4, 4);
        return v1;
    }
    /**
     * Where a ray starts: k = 0 static hierarchy, 1 top level
     * @param {number} k
     * @returns {number}
     */
    root(k) {
        const ret = wasm.rtscene_root(this.__wbg_ptr, k);
        return ret >>> 0;
    }
    /**
     * @returns {number}
     */
    rows() {
        const ret = wasm.rtscene_rows(this.__wbg_ptr);
        return ret >>> 0;
    }
    /**
     * @param {number} id
     * @returns {number}
     */
    count(id) {
        const ret = wasm.rtscene_count(this.__wbg_ptr, id);
        return ret >>> 0;
    }
    /**
     * @param {number} id
     * @returns {number}
     */
    first(id) {
        const ret = wasm.rtscene_first(this.__wbg_ptr, id);
        return ret >>> 0;
    }
    /**
     * Cells that `commit` wrote: first, count
     * @returns {Uint32Array}
     */
    fresh() {
        const ret = wasm.rtscene_fresh(this.__wbg_ptr);
        var v1 = getArrayU32FromWasm0(ret[0], ret[1]).slice();
        wasm.__wbindgen_free(ret[0], ret[1] * 4, 4);
        return v1;
    }
    /**
     * Reserve room for a hierarchy by its header; -1 = does not fit
     * @param {Uint32Array} header
     * @returns {number}
     */
    place(header) {
        const ptr0 = passArray32ToWasm0(header, wasm.__wbindgen_malloc);
        const len0 = WASM_VECTOR_LEN;
        const ret = wasm.rtscene_place(this.__wbg_ptr, ptr0, len0);
        return ret;
    }
    /**
     * @returns {number}
     */
    stack() {
        const ret = wasm.rtscene_stack(this.__wbg_ptr);
        return ret >>> 0;
    }
    /**
     * How far a sphere can move along the unit vector d: distance, direction from the contact to its centre (0 0 0 = free all the way)
     * @param {number} ox
     * @param {number} oy
     * @param {number} oz
     * @param {number} dx
     * @param {number} dy
     * @param {number} dz
     * @param {number} tmax
     * @param {number} radius
     * @returns {Float32Array}
     */
    sweep(ox, oy, oz, dx, dy, dz, tmax, radius) {
        const ret = wasm.rtscene_sweep(this.__wbg_ptr, ox, oy, oz, dx, dy, dz, tmax, radius);
        var v1 = getArrayF32FromWasm0(ret[0], ret[1]).slice();
        wasm.__wbindgen_free(ret[0], ret[1] * 4, 4);
        return v1;
    }
    /**
     * New top level for the current placements; false = no room for it
     * @returns {boolean}
     */
    commit() {
        const ret = wasm.rtscene_commit(this.__wbg_ptr);
        return ret !== 0;
    }
    /**
     * NaN outside of the height field
     * @param {number} x
     * @param {number} z
     * @returns {number}
     */
    height(x, z) {
        const ret = wasm.rtscene_height(this.__wbg_ptr, x, z);
        return ret;
    }
    /**
     * Number of the source triangle of a hit (pair cell * 2 + triangle) within its hierarchy
     * @param {number} prim
     * @returns {number}
     */
    source(prim) {
        const ret = wasm.rtscene_source(this.__wbg_ptr, prim);
        return ret >>> 0;
    }
    /**
     * Item that an instance cell of the current top level belongs to
     * @param {number} cell
     * @returns {number}
     */
    item_of(cell) {
        const ret = wasm.rtscene_item_of(this.__wbg_ptr, cell);
        return ret >>> 0;
    }
    /**
     * `yaw` in degrees about the vertical. `data`: up to 8 words for shading
     * @param {number} blas
     * @param {number} x
     * @param {number} y
     * @param {number} z
     * @param {number} yaw
     * @param {number} scale
     * @param {Uint32Array} data
     * @returns {number}
     */
    add_item(blas, x, y, z, yaw, scale, data) {
        const ptr0 = passArray32ToWasm0(data, wasm.__wbindgen_malloc);
        const len0 = WASM_VECTOR_LEN;
        const ret = wasm.rtscene_add_item(this.__wbg_ptr, blas, x, y, z, yaw, scale, ptr0, len0);
        return ret >>> 0;
    }
    /**
     * @returns {number}
     */
    attr_ptr() {
        const ret = wasm.rtscene_attr_ptr(this.__wbg_ptr);
        return ret >>> 0;
    }
    /**
     * Is something other than glass or a lamp in the way?
     * @param {number} ox
     * @param {number} oy
     * @param {number} oz
     * @param {number} dx
     * @param {number} dy
     * @param {number} dz
     * @param {number} tmax
     * @returns {boolean}
     */
    occluded(ox, oy, oz, dx, dy, dz, tmax) {
        const ret = wasm.rtscene_occluded(this.__wbg_ptr, ox, oy, oz, dx, dy, dz, tmax);
        return ret !== 0;
    }
    /**
     * Addresses of the two halves of the texture in the memory of the module, for uploads without copies
     * @returns {number}
     */
    cells_ptr() {
        const ret = wasm.rtscene_cells_ptr(this.__wbg_ptr);
        return ret >>> 0;
    }
    /**
     * @param {number} id
     */
    drop_blas(id) {
        wasm.rtscene_drop_blas(this.__wbg_ptr, id);
    }
    /**
     * @param {number} i
     */
    drop_item(i) {
        wasm.rtscene_drop_item(this.__wbg_ptr, i);
    }
    /**
     * The hierarchy of everything static (NONE = u32::MAX)
     * @param {number} id
     */
    set_fixed(id) {
        wasm.rtscene_set_fixed(this.__wbg_ptr, id);
    }
    /**
     * @param {number} i
     * @param {Uint32Array} data
     */
    set_words(i, data) {
        const ptr0 = passArray32ToWasm0(data, wasm.__wbindgen_malloc);
        const len0 = WASM_VECTOR_LEN;
        wasm.rtscene_set_words(this.__wbg_ptr, i, ptr0, len0);
    }
    /**
     * @param {number} i
     * @param {boolean} on
     */
    show_item(i, on) {
        wasm.rtscene_show_item(this.__wbg_ptr, i, on);
    }
}

const TracerFinalization = (typeof FinalizationRegistry === 'undefined')
    ? { register: () => {}, unregister: () => {} }
    : new FinalizationRegistry(ptr => wasm.__wbg_tracer_free(ptr >>> 0, 1));

export class Tracer {

    __destroy_into_raw() {
        const ptr = this.__wbg_ptr;
        this.__wbg_ptr = 0;
        TracerFinalization.unregister(this);
        return ptr;
    }

    free() {
        const ptr = this.__destroy_into_raw();
        wasm.__wbg_tracer_free(ptr, 0);
    }
    /**
     * Building frame; `fov`: vertical, degrees. Clears the image.
     * @param {Float32Array} eye
     * @param {Float32Array} look
     * @param {number} fov
     * @param {number} width
     * @param {number} height
     */
    set_camera(eye, look, fov, width, height) {
        const ptr0 = passArrayF32ToWasm0(eye, wasm.__wbindgen_malloc);
        const len0 = WASM_VECTOR_LEN;
        const ptr1 = passArrayF32ToWasm0(look, wasm.__wbindgen_malloc);
        const len1 = WASM_VECTOR_LEN;
        const ret = wasm.tracer_set_camera(this.__wbg_ptr, ptr0, len0, ptr1, len1, fov, width, height);
        if (ret[1]) {
            throw takeFromExternrefTable0(ret[0]);
        }
    }
    /**
     * RGBA8 pixels of one map (`albedo`, `normal`, `arh`) of a texture set or atlas. Sets that are not handed over use their average colour.
     * @param {string} set
     * @param {string} map
     * @param {number} w
     * @param {number} h
     * @param {Uint8Array} rgba
     */
    add_texture(set, map, w, h, rgba) {
        const ptr0 = passStringToWasm0(set, wasm.__wbindgen_malloc, wasm.__wbindgen_realloc);
        const len0 = WASM_VECTOR_LEN;
        const ptr1 = passStringToWasm0(map, wasm.__wbindgen_malloc, wasm.__wbindgen_realloc);
        const len1 = WASM_VECTOR_LEN;
        const ptr2 = passArray8ToWasm0(rgba, wasm.__wbindgen_malloc);
        const len2 = WASM_VECTOR_LEN;
        const ret = wasm.tracer_add_texture(this.__wbg_ptr, ptr0, len0, ptr1, len1, w, h, ptr2, len2);
        if (ret[1]) {
            throw takeFromExternrefTable0(ret[0]);
        }
    }
    /**
     * `clamp`: limit in kilonits for light that arrives after a bounce (fireflies), 0 = off; what the camera sees directly is never limited.
     * `roulette`: bounces after which dark paths may end early (0 = as usual)
     * @param {number} bounces
     * @param {number} clamp
     * @param {number} roulette
     */
    set_quality(bounces, clamp, roulette) {
        wasm.tracer_set_quality(this.__wbg_ptr, bounces, clamp, roulette);
    }
    /**
     * The sky as surfaces are lit by it (same layout, any size), after `set_sky`; pane: how much of it panes mirror instead of the visible one (0..1)
     * @param {number} w
     * @param {number} h
     * @param {Uint32Array} px
     * @param {number} scale
     * @param {number} pane
     */
    set_lamp_sky(w, h, px, scale, pane) {
        const ptr0 = passArray32ToWasm0(px, wasm.__wbindgen_malloc);
        const len0 = WASM_VECTOR_LEN;
        const ret = wasm.tracer_set_lamp_sky(this.__wbg_ptr, w, h, ptr0, len0, scale, pane);
        if (ret[1]) {
            throw takeFromExternrefTable0(ret[0]);
        }
    }
    /**
     * 14 numbers per copy: columns of the 3 x 4 matrix, variant (car colour), office (0 = as in the vertices)
     * @param {number} mesh
     * @param {Float32Array} items
     */
    add_instances(mesh, items) {
        const ptr0 = passArrayF32ToWasm0(items, wasm.__wbindgen_malloc);
        const len0 = WASM_VECTOR_LEN;
        wasm.tracer_add_instances(this.__wbg_ptr, mesh, ptr0, len0);
    }
    /**
     * Hands the textures that arrived since `make` to the materials
     */
    textures_done() {
        wasm.tracer_textures_done(this.__wbg_ptr);
    }
    /**
     * `materials`: text of data/materials.json or a table of the same form
     * @param {string} materials
     */
    constructor(materials) {
        const ptr0 = passStringToWasm0(materials, wasm.__wbindgen_malloc, wasm.__wbindgen_realloc);
        const len0 = WASM_VECTOR_LEN;
        const ret = wasm.tracer_new(ptr0, len0);
        if (ret[2]) {
            throw takeFromExternrefTable0(ret[1]);
        }
        this.__wbg_ptr = ret[0] >>> 0;
        TracerFinalization.register(this, this.__wbg_ptr, this);
        return this;
    }
    /**
     * First surface along a ray (building frame): distance, normal x, y, z, position x, y, z, instance, triangle; empty if there is none. `dir` must have length 1.
     * @param {Float32Array} org
     * @param {Float32Array} dir
     * @param {number} max
     * @returns {Float32Array}
     */
    cast(org, dir, max) {
        const ptr0 = passArrayF32ToWasm0(org, wasm.__wbindgen_malloc);
        const len0 = WASM_VECTOR_LEN;
        const ptr1 = passArrayF32ToWasm0(dir, wasm.__wbindgen_malloc);
        const len1 = WASM_VECTOR_LEN;
        const ret = wasm.tracer_cast(this.__wbg_ptr, ptr0, len0, ptr1, len1, max);
        if (ret[3]) {
            throw takeFromExternrefTable0(ret[2]);
        }
        var v3 = getArrayF32FromWasm0(ret[0], ret[1]).slice();
        wasm.__wbindgen_free(ret[0], ret[1] * 4, 4);
        return v3;
    }
    /**
     * Builds the hierarchies. Cut-out textures must be there already, the others may follow with `add_texture` and `textures_done`.
     * `merge`: things that stand in the scene once become one mesh; that takes about twice the memory while it is built
     * @param {boolean} merge
     */
    make(merge) {
        wasm.tracer_make(this.__wbg_ptr, merge);
    }
    /**
     * Raw sums, 16 floats per pixel (`rt_core::film::Pixel`: rgb + count first). Sums of several workers can simply be added.
     * @returns {Float32Array}
     */
    sums() {
        const ret = wasm.tracer_sums(this.__wbg_ptr);
        var v1 = getArrayF32FromWasm0(ret[0], ret[1]).slice();
        wasm.__wbindgen_free(ret[0], ret[1] * 4, 4);
        return v1;
    }
    /**
     * The samples `first..first + count` of a rectangle, `LANES` sums per pixel. `div`: 1 = full resolution, 4 = a quarter in each direction
     * @param {number} x0
     * @param {number} y0
     * @param {number} x1
     * @param {number} y1
     * @param {number} div
     * @param {number} first
     * @param {number} count
     * @param {number} log2_spp
     * @returns {Float32Array}
     */
    tile(x0, y0, x1, y1, div, first, count, log2_spp) {
        const ret = wasm.tracer_tile(this.__wbg_ptr, x0, y0, x1, y1, div, first, count, log2_spp);
        if (ret[3]) {
            throw takeFromExternrefTable0(ret[2]);
        }
        var v1 = getArrayF32FromWasm0(ret[0], ret[1]).slice();
        wasm.__wbindgen_free(ret[0], ret[1] * 4, 4);
        return v1;
    }
    /**
     * Hierarchies, light tree and sky for a local clock time in hours. Consumes everything added so far.
     * @param {number} hours
     */
    build(hours) {
        wasm.tracer_build(this.__wbg_ptr, hours);
    }
    /**
     * Tone-mapped RGBA8 for a canvas
     * @param {number} exposure
     * @param {boolean} denoise
     * @returns {Uint8Array}
     */
    image(exposure, denoise) {
        const ret = wasm.tracer_image(this.__wbg_ptr, exposure, denoise);
        var v1 = getArrayU8FromWasm0(ret[0], ret[1]).slice();
        wasm.__wbindgen_free(ret[0], ret[1] * 1, 1);
        return v1;
    }
    /**
     * unique triangles, triangles with instances, bytes of the hierarchies, lamps, bytes of the textures
     * @returns {Float64Array}
     */
    stats() {
        const ret = wasm.tracer_stats(this.__wbg_ptr);
        var v1 = getArrayF64FromWasm0(ret[0], ret[1]).slice();
        wasm.__wbindgen_free(ret[0], ret[1] * 8, 8);
        return v1;
    }
    /**
     * Averages of a block of sums whose upper left pixel is (x, y): 8 values per pixel of the inner rectangle `crop` (x0, y0, x1, y1 inside the block) = radiance,
     * distance of the first surface (0 = none), share of the background (three colours), share of the samples that hit something. `radius` > 0: radiance denoised
     * with this search radius; the block should then be 10 to 20 pixels larger than the crop
     * @param {number} x
     * @param {number} y
     * @param {number} w
     * @param {number} h
     * @param {number} div
     * @param {Float32Array} film
     * @param {Uint32Array} crop
     * @param {number} radius
     * @param {number} passes
     * @returns {Float32Array}
     */
    finish(x, y, w, h, div, film, crop, radius, passes) {
        const ptr0 = passArrayF32ToWasm0(film, wasm.__wbindgen_malloc);
        const len0 = WASM_VECTOR_LEN;
        const ptr1 = passArray32ToWasm0(crop, wasm.__wbindgen_malloc);
        const len1 = WASM_VECTOR_LEN;
        const ret = wasm.tracer_finish(this.__wbg_ptr, x, y, w, h, div, ptr0, len0, ptr1, len1, radius, passes);
        if (ret[3]) {
            throw takeFromExternrefTable0(ret[2]);
        }
        var v3 = getArrayF32FromWasm0(ret[0], ret[1]).slice();
        wasm.__wbindgen_free(ret[0], ret[1] * 4, 4);
        return v3;
    }
    /**
     * Add the samples `first..first + count` to a rectangle. `log2_spp`: planned total, for the distribution of the sample points.
     * @param {number} x0
     * @param {number} y0
     * @param {number} x1
     * @param {number} y1
     * @param {number} first
     * @param {number} count
     * @param {number} log2_spp
     */
    render(x0, y0, x1, y1, first, count, log2_spp) {
        const ret = wasm.tracer_render(this.__wbg_ptr, x0, y0, x1, y1, first, count, log2_spp);
        if (ret[1]) {
            throw takeFromExternrefTable0(ret[0]);
        }
    }
    /**
     * Uncompressed GLB (CONTRACT section 4). `items`: x, y, z, rot, scale, variant per instance, as in CONTRACT 3.6; empty = once, at the origin.
     * @param {Uint8Array} data
     * @param {string} name
     * @param {string} lod
     * @param {Float32Array} items
     */
    add_glb(data, name, lod, items) {
        const ptr0 = passArray8ToWasm0(data, wasm.__wbindgen_malloc);
        const len0 = WASM_VECTOR_LEN;
        const ptr1 = passStringToWasm0(name, wasm.__wbindgen_malloc, wasm.__wbindgen_realloc);
        const len1 = WASM_VECTOR_LEN;
        const ptr2 = passStringToWasm0(lod, wasm.__wbindgen_malloc, wasm.__wbindgen_realloc);
        const len2 = WASM_VECTOR_LEN;
        const ptr3 = passArrayF32ToWasm0(items, wasm.__wbindgen_malloc);
        const len3 = WASM_VECTOR_LEN;
        const ret = wasm.tracer_add_glb(this.__wbg_ptr, ptr0, len0, ptr1, len1, ptr2, len2, ptr3, len3);
        if (ret[1]) {
            throw takeFromExternrefTable0(ret[0]);
        }
    }
    /**
     * Sky, clouds and skyline as one picture (see `Far`), its scale, and the sun: direction towards it and illuminance in kilolux (0 = none)
     * @param {number} w
     * @param {number} h
     * @param {Uint32Array} px
     * @param {number} scale
     * @param {Float32Array} sun_dir
     * @param {Float32Array} sun_e
     */
    set_sky(w, h, px, scale, sun_dir, sun_e) {
        const ptr0 = passArray32ToWasm0(px, wasm.__wbindgen_malloc);
        const len0 = WASM_VECTOR_LEN;
        const ptr1 = passArrayF32ToWasm0(sun_dir, wasm.__wbindgen_malloc);
        const len1 = WASM_VECTOR_LEN;
        const ptr2 = passArrayF32ToWasm0(sun_e, wasm.__wbindgen_malloc);
        const len2 = WASM_VECTOR_LEN;
        const ret = wasm.tracer_set_sky(this.__wbg_ptr, w, h, ptr0, len0, scale, ptr1, len1, ptr2, len2);
        if (ret[1]) {
            throw takeFromExternrefTable0(ret[0]);
        }
    }
    /**
     * `verts`: 8 words per vertex as in `rt_core::scene::Vertex` (position, octahedral normal, uv, tint, office | (1 + pane) << 12); `tris`: 3 indices each, `mats`: row per
     * triangle, `panes`: width, height, random number, kind
     * @param {Uint32Array} verts
     * @param {Uint32Array} tris
     * @param {Uint16Array} mats
     * @param {Float32Array} panes
     * @returns {number}
     */
    add_mesh(verts, tris, mats, panes) {
        const ptr0 = passArray32ToWasm0(verts, wasm.__wbindgen_malloc);
        const len0 = WASM_VECTOR_LEN;
        const ptr1 = passArray32ToWasm0(tris, wasm.__wbindgen_malloc);
        const len1 = WASM_VECTOR_LEN;
        const ptr2 = passArray16ToWasm0(mats, wasm.__wbindgen_malloc);
        const len2 = WASM_VECTOR_LEN;
        const ptr3 = passArrayF32ToWasm0(panes, wasm.__wbindgen_malloc);
        const len3 = WASM_VECTOR_LEN;
        const ret = wasm.tracer_add_mesh(this.__wbg_ptr, ptr0, len0, ptr1, len1, ptr2, len2, ptr3, len3);
        if (ret[2]) {
            throw takeFromExternrefTable0(ret[1]);
        }
        return ret[0] >>> 0;
    }
    /**
     * Exposure that puts the image's key value to middle grey
     * @returns {number}
     */
    exposure() {
        const ret = wasm.tracer_exposure(this.__wbg_ptr);
        return ret;
    }
    /**
     * The additions of the app's shader (`Look`): `noise` = macroNoise(n, n) of src/render/mat_textures.js, `wet` 0..1; plants take their tint from the instance's variant
     * @param {number} n
     * @param {Uint8Array} noise
     * @param {number} wet
     */
    set_look(n, noise, wet) {
        const ptr0 = passArray8ToWasm0(noise, wasm.__wbindgen_malloc);
        const len0 = WASM_VECTOR_LEN;
        const ret = wasm.tracer_set_look(this.__wbg_ptr, n, ptr0, len0, wet);
        if (ret[1]) {
            throw takeFromExternrefTable0(ret[0]);
        }
    }
    /**
     * Names of the material rows used by `add_mesh`, one per line
     * @param {string} names
     */
    set_rows(names) {
        const ptr0 = passStringToWasm0(names, wasm.__wbindgen_malloc, wasm.__wbindgen_realloc);
        const len0 = WASM_VECTOR_LEN;
        wasm.tracer_set_rows(this.__wbg_ptr, ptr0, len0);
    }
    /**
     * Moves the sun, switches the lamps accordingly and clears the image
     * @param {number} hours
     */
    set_time(hours) {
        wasm.tracer_set_time(this.__wbg_ptr, hours);
    }
    /**
     * Camera of three.js: `matrixWorld` and `projectionMatrix` (a shifted lens is part of it). `aperture`: lens radius in metres, 0 = everything sharp; `focus`: distance of
     * the sharp plane along the view axis. `split`: directly visible sky goes to the lanes 16-18 instead of the radiance
     * @param {Float32Array} world
     * @param {Float32Array} proj
     * @param {number} width
     * @param {number} height
     * @param {number} aperture
     * @param {number} focus
     * @param {boolean} split
     */
    set_view(world, proj, width, height, aperture, focus, split) {
        const ptr0 = passArrayF32ToWasm0(world, wasm.__wbindgen_malloc);
        const len0 = WASM_VECTOR_LEN;
        const ptr1 = passArrayF32ToWasm0(proj, wasm.__wbindgen_malloc);
        const len1 = WASM_VECTOR_LEN;
        const ret = wasm.tracer_set_view(this.__wbg_ptr, ptr0, len0, ptr1, len1, width, height, aperture, focus, split);
        if (ret[1]) {
            throw takeFromExternrefTable0(ret[0]);
        }
    }
    /**
     * Turns a row into glass. `v`: reflectance outside, reflectance room side, transmittance, colour of an opaque panel behind it (three numbers each), ghost, coated (0 | 1), tilt, bow, wave,
     * frosted marking (0 none, 1 dots, 2 lines, 3 band; may be missing)
     * @param {number} row
     * @param {Float32Array} v
     */
    set_glass(row, v) {
        const ptr0 = passArrayF32ToWasm0(v, wasm.__wbindgen_malloc);
        const len0 = WASM_VECTOR_LEN;
        const ret = wasm.tracer_set_glass(this.__wbg_ptr, row, ptr0, len0);
        if (ret[1]) {
            throw takeFromExternrefTable0(ret[0]);
        }
    }
    /**
     * Dimmers 0..1 of the eight lamp channels and of every office
     * @param {Float32Array} channels
     * @param {Float32Array} offices
     */
    set_lamps(channels, offices) {
        const ptr0 = passArrayF32ToWasm0(channels, wasm.__wbindgen_malloc);
        const len0 = WASM_VECTOR_LEN;
        const ptr1 = passArrayF32ToWasm0(offices, wasm.__wbindgen_malloc);
        const len1 = WASM_VECTOR_LEN;
        const ret = wasm.tracer_set_lamps(this.__wbg_ptr, ptr0, len0, ptr1, len1);
        if (ret[1]) {
            throw takeFromExternrefTable0(ret[0]);
        }
    }
}

async function __wbg_load(module, imports) {
    if (typeof Response === 'function' && module instanceof Response) {
        if (typeof WebAssembly.instantiateStreaming === 'function') {
            try {
                return await WebAssembly.instantiateStreaming(module, imports);

            } catch (e) {
                if (module.headers.get('Content-Type') != 'application/wasm') {
                    console.warn("`WebAssembly.instantiateStreaming` failed because your server does not serve Wasm with `application/wasm` MIME type. Falling back to `WebAssembly.instantiate` which is slower. Original error:\n", e);

                } else {
                    throw e;
                }
            }
        }

        const bytes = await module.arrayBuffer();
        return await WebAssembly.instantiate(bytes, imports);

    } else {
        const instance = await WebAssembly.instantiate(module, imports);

        if (instance instanceof WebAssembly.Instance) {
            return { instance, module };

        } else {
            return instance;
        }
    }
}

function __wbg_get_imports() {
    const imports = {};
    imports.wbg = {};
    imports.wbg.__wbindgen_error_new = function(arg0, arg1) {
        const ret = new Error(getStringFromWasm0(arg0, arg1));
        return ret;
    };
    imports.wbg.__wbindgen_init_externref_table = function() {
        const table = wasm.__wbindgen_export_0;
        const offset = table.grow(4);
        table.set(0, undefined);
        table.set(offset + 0, undefined);
        table.set(offset + 1, null);
        table.set(offset + 2, true);
        table.set(offset + 3, false);
        ;
    };
    imports.wbg.__wbindgen_throw = function(arg0, arg1) {
        throw new Error(getStringFromWasm0(arg0, arg1));
    };

    return imports;
}

function __wbg_init_memory(imports, memory) {

}

function __wbg_finalize_init(instance, module) {
    wasm = instance.exports;
    __wbg_init.__wbindgen_wasm_module = module;
    cachedFloat32ArrayMemory0 = null;
    cachedFloat64ArrayMemory0 = null;
    cachedUint16ArrayMemory0 = null;
    cachedUint32ArrayMemory0 = null;
    cachedUint8ArrayMemory0 = null;


    wasm.__wbindgen_start();
    return wasm;
}

function initSync(module) {
    if (wasm !== undefined) return wasm;


    if (typeof module !== 'undefined') {
        if (Object.getPrototypeOf(module) === Object.prototype) {
            ({module} = module)
        } else {
            console.warn('using deprecated parameters for `initSync()`; pass a single object instead')
        }
    }

    const imports = __wbg_get_imports();

    __wbg_init_memory(imports);

    if (!(module instanceof WebAssembly.Module)) {
        module = new WebAssembly.Module(module);
    }

    const instance = new WebAssembly.Instance(module, imports);

    return __wbg_finalize_init(instance, module);
}

async function __wbg_init(module_or_path) {
    if (wasm !== undefined) return wasm;


    if (typeof module_or_path !== 'undefined') {
        if (Object.getPrototypeOf(module_or_path) === Object.prototype) {
            ({module_or_path} = module_or_path)
        } else {
            console.warn('using deprecated parameters for the initialization function; pass a single object instead')
        }
    }

    if (typeof module_or_path === 'undefined') {
        module_or_path = new URL('rt_photo_bg.wasm', import.meta.url);
    }
    const imports = __wbg_get_imports();

    if (typeof module_or_path === 'string' || (typeof Request === 'function' && module_or_path instanceof Request) || (typeof URL === 'function' && module_or_path instanceof URL)) {
        module_or_path = fetch(module_or_path);
    }

    __wbg_init_memory(imports);

    const { instance, module } = await __wbg_load(await module_or_path, imports);

    return __wbg_finalize_init(instance, module);
}

export { initSync };
export default __wbg_init;
