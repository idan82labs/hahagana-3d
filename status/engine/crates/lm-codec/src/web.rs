//! Plain interface for the browser, no bindings. The other side: src/render/bake_codec.js
use crate::decode;

static mut RESULT: Vec<u8> = vec![];

/// Memory for the parts of a file. It is never given back: the page throws the whole module instance away after every map
#[no_mangle]
pub extern "C" fn room(bytes: usize) -> *mut u8 {
    Box::leak(vec![0u64; bytes / 8 + 1].into_boxed_slice()).as_mut_ptr().cast()
}
/// `parts`: pairs of address and length (u32). Returns the size of the maps (0 = not readable) with the address of the pixels in `out[0]` and the number of channels in `out[1]`
///
/// # Safety
/// The addresses must come from `room`
#[no_mangle]
pub unsafe extern "C" fn unpack(parts: *const u32, count: usize, out: *mut u32) -> u32 {
    let list: Vec<&[u8]> = std::slice::from_raw_parts(parts, count * 2).chunks_exact(2).map(|p| std::slice::from_raw_parts(p[0] as *const u8, p[1] as usize)).collect();
    let Some(d) = decode(&list) else { return 0 };
    let px = d.rgba();
    *out = px.as_ptr() as u32;
    *out.add(1) = d.channels as u32;
    let size = d.size as u32;
    *std::ptr::addr_of_mut!(RESULT) = px;
    size
}
/// Light volume, see `volume`. Returns the number of bytes (0 = not readable), their address in `out[0]`
///
/// # Safety
/// The addresses must come from `room`
#[no_mangle]
pub unsafe extern "C" fn volume(file: *const u8, bytes: usize, out: *mut u32) -> u32 {
    let Some((_, px)) = crate::volume::decode(std::slice::from_raw_parts(file, bytes)) else { return 0 };
    let n = px.len() as u32;
    *out = px.as_ptr() as u32;
    *std::ptr::addr_of_mut!(RESULT) = px;
    n
}

/// Maps in strips, see `strips`: only in the file for phones, assets/bake/lm_strips.wasm. The other side: src/render/bake_strips.js
#[cfg(feature = "strips")]
mod phone {
    use crate::strips::Strips;
    static mut PASS: Option<Strips> = None;
    static mut RANDOM: Option<u32> = None;
    static mut STRIP: Vec<u8> = vec![];

    /// Rows `from`..`to` of the map in `parts` (as for `unpack`). Returns the size of the maps (0 = not readable), the number of channels in `out[0]`. The passes of a map must follow each other from the top
    ///
    /// # Safety
    /// The addresses must come from `room`
    #[no_mangle]
    pub unsafe extern "C" fn open(parts: *const u32, count: usize, from: usize, to: usize, out: *mut u32) -> u32 {
        let list: Vec<&[u8]> = std::slice::from_raw_parts(parts, count * 2).chunks_exact(2).map(|p| std::slice::from_raw_parts(p[0] as *const u8, p[1] as usize)).collect();
        let pass = &mut *std::ptr::addr_of_mut!(PASS);
        *pass = None; // the pass before gives its memory back first
        *pass = Strips::open(&list, from, to, RANDOM.unwrap_or(Strips::seed()));
        let Some(p) = pass else { return 0 };
        *out = p.channels() as u32;
        p.size() as u32
    }
    /// The next `rows` rows of all images, one image after the other. The address is good until the next call
    ///
    /// # Safety
    /// After `open`
    #[no_mangle]
    pub unsafe extern "C" fn strip(rows: usize) -> *const u8 {
        let strip = &mut *std::ptr::addr_of_mut!(STRIP);
        if let Some(p) = &mut *std::ptr::addr_of_mut!(PASS) {
            p.next(rows, strip);
            RANDOM = Some(p.random());
        }
        strip.as_ptr()
    }
}
