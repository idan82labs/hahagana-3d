//! Data-parallel helpers: rayon with the `parallel` feature, plain loops without it (WASM).

/// `f(y, row)` for every row of a `width`-wide image
pub fn rows<T: Send>(data: &mut [T], width: usize, f: impl Fn(usize, &mut [T]) + Sync + Send) {
    #[cfg(feature = "parallel")]
    {
        use rayon::prelude::*;
        data.par_chunks_mut(width.max(1)).enumerate().for_each(|(y, r)| f(y, r));
    }
    #[cfg(not(feature = "parallel"))]
    data.chunks_mut(width.max(1)).enumerate().for_each(|(y, r)| f(y, r));
}
/// `(0..n).map(f).collect()`, results in order
pub fn map<T: Send>(n: usize, f: impl Fn(usize) -> T + Sync + Send) -> Vec<T> {
    #[cfg(feature = "parallel")]
    {
        use rayon::prelude::*;
        (0..n).into_par_iter().map(f).collect()
    }
    #[cfg(not(feature = "parallel"))]
    (0..n).map(f).collect()
}
