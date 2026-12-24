//! Heavy work of the page that has nothing to do with ray tracing: culling of the instances, noise tables, maps, merging of geometry.
//! No imports, plain numbers and addresses: `src/core/native.js` can start as many copies of the module as it likes, one on the main thread for what a frame waits for and
//! others in workers. Every function gives the same result as the JavaScript that it replaces and that stays for browsers without WebAssembly (tests: src/core/test).
pub mod ceil;
pub mod coarse;
pub mod four;
pub mod instances;
pub mod js;
pub mod maps;
pub mod merge;
pub mod noise;
use std::alloc::{alloc_zeroed, dealloc, Layout};

fn layout(bytes: usize) -> Layout {
    Layout::from_size_align(bytes.max(16), 16).unwrap()
}
/// Memory for numbers that go in or come out: aligned to 16 bytes, zeros
#[no_mangle]
pub extern "C" fn room(bytes: usize) -> *mut u8 {
    unsafe { alloc_zeroed(layout(bytes)) }
}
/// numbers that JavaScript has put there; none: whatever the address
pub(crate) unsafe fn read<'a, T>(p: *const T, n: usize) -> &'a [T] {
    if n == 0 { &[] } else { std::slice::from_raw_parts(p, n) }
}
/// # Safety
/// `p` comes from `room` with the same size
#[no_mangle]
pub unsafe extern "C" fn drop_room(p: *mut u8, bytes: usize) {
    dealloc(p, layout(bytes))
}
/// Tileable noise of n x n texels, resampled to w x h; RGBA8
/// # Safety
/// `out` has room for the picture (all functions of this kind)
#[no_mangle]
pub unsafe extern "C" fn macro_noise(out: *mut u8, w: usize, h: usize, n: usize) {
    std::slice::from_raw_parts_mut(out, w * h * 4).copy_from_slice(&noise::resample(&noise::base(n), n, w, h))
}
#[no_mangle]
pub unsafe extern "C" fn grit_noise(out: *mut u8, w: usize, h: usize, cell: usize) {
    std::slice::from_raw_parts_mut(out, w * h * 4).copy_from_slice(&noise::grit(w, h, cell))
}
#[no_mangle]
pub unsafe extern "C" fn wave_noise(out: *mut u8, w: usize, h: usize) {
    std::slice::from_raw_parts_mut(out, w * h * 4).copy_from_slice(&noise::wave(w, h))
}
