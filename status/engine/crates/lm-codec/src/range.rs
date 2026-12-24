//! Adaptive binary range coder (carry propagation as in LZMA) with probabilities that mix a fast and a slow estimate.

/// Probability of a zero, 16 bit, estimated at two speeds
#[derive(Clone, Copy)]
pub struct Prob(u16, u16);
impl Prob {
    pub const NEW: Prob = Prob(1 << 15, 1 << 15);
    #[inline(always)]
    fn zero(self) -> u32 {
        ((self.0 as u32 + self.1 as u32) >> 1).clamp(48, 65488)
    }
    #[inline(always)]
    fn learn(&mut self, bit: u32) {
        if bit == 0 {
            self.0 += (65535 - self.0) >> 4;
            self.1 += (65535 - self.1) >> 7;
        } else {
            self.0 -= self.0 >> 4;
            self.1 -= self.1 >> 7;
        }
    }
}

/// Writer and reader share the code that walks through the data: the writer passes the bits through, the reader ignores what it is given
pub trait Coder {
    fn bit(&mut self, p: &mut Prob, bit: u32) -> u32;
    /// even chances
    fn raw(&mut self, bit: u32) -> u32;
    fn raws(&mut self, v: u32, n: u32) -> u32 {
        (0..n).rev().fold(0, |a, i| a << 1 | self.raw(v >> i & 1))
    }
    /// numbers from 0, small ones are likely
    fn number(&mut self, p: &mut [Prob], v: u32) -> u32 {
        let mut n = 0;
        while (n as usize) < p.len() {
            if self.bit(&mut p[n as usize], (v > n) as u32) == 0 {
                return n;
            }
            n += 1;
        }
        // Exp-Golomb
        let r = v.wrapping_sub(n).wrapping_add(1);
        let want = 31 - (r | 1).leading_zeros();
        let mut k = 0;
        while k < 24 && self.raw((k < want) as u32) == 1 {
            k += 1;
        }
        n + (1 << k | self.raws(r & ((1 << k) - 1), k)) - 1
    }
    fn signed(&mut self, p: &mut [Prob], v: i32) -> i32 {
        let m = self.number(p, v.unsigned_abs()) as i32;
        if m != 0 && self.raw((v < 0) as u32) == 1 { -m } else { m }
    }
}

pub struct Writer {
    low: u64,
    range: u32,
    cache: u8,
    pending: u64,
    out: Vec<u8>,
}
impl Default for Writer {
    fn default() -> Self {
        Writer { low: 0, range: u32::MAX, cache: 0, pending: 1, out: vec![] }
    }
}
impl Writer {
    fn shift(&mut self) {
        if (self.low as u32) < 0xff00_0000 || self.low >> 32 != 0 {
            let carry = (self.low >> 32) as u8;
            let mut b = self.cache;
            while self.pending > 0 {
                self.out.push(b.wrapping_add(carry));
                b = 0xff;
                self.pending -= 1;
            }
            self.cache = (self.low >> 24) as u8;
        }
        self.pending += 1;
        self.low = (self.low & 0x00ff_ffff) << 8;
    }
    fn settle(&mut self) {
        while self.range < 1 << 24 {
            self.range <<= 8;
            self.shift();
        }
    }
    pub fn finish(mut self) -> Vec<u8> {
        (0..5).for_each(|_| self.shift());
        // the first byte is always 0; trailing zeros are implied
        self.out.remove(0);
        while self.out.last() == Some(&0) {
            self.out.pop();
        }
        self.out
    }
}
impl Coder for Writer {
    fn bit(&mut self, p: &mut Prob, bit: u32) -> u32 {
        let bound = (self.range >> 16) * p.zero();
        if bit == 0 {
            self.range = bound;
        } else {
            self.low += bound as u64;
            self.range -= bound;
        }
        p.learn(bit);
        self.settle();
        bit
    }
    fn raw(&mut self, bit: u32) -> u32 {
        self.range >>= 1;
        if bit != 0 {
            self.low += self.range as u64;
        }
        self.settle();
        bit
    }
}

pub struct Reader<'a> {
    data: &'a [u8],
    at: usize,
    code: u32,
    range: u32,
}
impl<'a> Reader<'a> {
    pub fn new(data: &'a [u8]) -> Reader<'a> {
        let mut r = Reader { data, at: 0, code: 0, range: u32::MAX };
        (0..4).for_each(|_| r.next());
        r
    }
    #[inline(always)]
    fn next(&mut self) {
        self.code = self.code << 8 | self.data.get(self.at).copied().unwrap_or(0) as u32;
        self.at += 1;
    }
    #[inline(always)]
    fn settle(&mut self) {
        while self.range < 1 << 24 {
            self.range <<= 8;
            self.next();
        }
    }
}
impl Coder for Reader<'_> {
    #[inline(always)]
    fn bit(&mut self, p: &mut Prob, _: u32) -> u32 {
        let bound = (self.range >> 16) * p.zero();
        let bit = (self.code >= bound) as u32;
        if bit == 0 {
            self.range = bound;
        } else {
            self.code -= bound;
            self.range -= bound;
        }
        p.learn(bit);
        self.settle();
        bit
    }
    #[inline(always)]
    fn raw(&mut self, _: u32) -> u32 {
        self.range >>= 1;
        let bit = (self.code >= self.range) as u32;
        if bit != 0 {
            self.code -= self.range;
        }
        self.settle();
        bit
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    fn walk(c: &mut impl Coder, v: &[i32]) -> Vec<i32> {
        let mut p = [Prob::NEW; 6];
        let mut q = Prob::NEW;
        v.iter().map(|&x| { let z = c.bit(&mut q, (x != 0) as u32); let s = c.signed(&mut p, x); let r = c.raws(x as u32 & 1023, 10); assert_eq!(r, s as u32 & 1023); if z == 0 { 0 } else { s } }).collect()
    }
    #[test]
    fn what_goes_in_comes_out() {
        let mut x = 12345u32;
        let v: Vec<i32> = (0..20000).map(|i| { x ^= x << 13; x ^= x >> 17; x ^= x << 5; let m = [1, 3, 40, 100_000][(x >> 20) as usize & 3]; if i % 5000 < 3000 { 0 } else { (x % m) as i32 - m as i32 / 2 } }).collect();
        let mut w = Writer::default();
        walk(&mut w, &v);
        let b = w.finish();
        assert_eq!(walk(&mut Reader::new(&b), &v.iter().map(|_| 7).collect::<Vec<_>>().iter().zip(&v).map(|(_, v)| *v).collect::<Vec<_>>()), v);
        // zeros cost next to nothing
        let mut w = Writer::default();
        let mut p = Prob::NEW;
        (0..100_000).for_each(|_| { w.bit(&mut p, 0); });
        assert!(w.finish().len() < 40);
    }
}
