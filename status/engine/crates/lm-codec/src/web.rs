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
