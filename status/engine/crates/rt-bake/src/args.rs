//! `--key value` command lines
use rt_core::math::*;
use std::str::FromStr;

pub struct Args(Vec<String>);
impl Args {
    pub fn new() -> Args {
        Args(std::env::args().skip(2).collect())
    }
    pub fn flag(&self, k: &str) -> bool {
        self.0.iter().any(|a| a.strip_prefix("--") == Some(k))
    }
    /// all values given for a key, e.g. several `--glb`
    pub fn all(&self, k: &str) -> Vec<&str> {
        self.0.windows(2).filter(|w| w[0].strip_prefix("--") == Some(k)).map(|w| w[1].as_str()).collect()
    }
    pub fn text(&self, k: &str) -> Option<&str> {
        self.all(k).last().copied()
    }
    pub fn get<T: FromStr>(&self, k: &str) -> Result<Option<T>, String> {
        self.text(k).map(|v| v.parse().map_err(|_| format!("--{k}: cannot read '{v}'"))).transpose()
    }
    pub fn or<T: FromStr>(&self, k: &str, d: T) -> Result<T, String> {
        Ok(self.get(k)?.unwrap_or(d))
    }
    pub fn vec3(&self, k: &str) -> Result<Option<Vec3>, String> {
        self.text(k)
            .map(|v| {
                let n: Vec<f32> = v.split(',').filter_map(|x| x.trim().parse().ok()).collect();
                if n.len() == 3 { Ok(vec3(n[0], n[1], n[2])) } else { Err(format!("--{k}: expected x,y,z instead of '{v}'")) }
            })
            .transpose()
    }
}
impl Default for Args {
    fn default() -> Self {
        Self::new()
    }
}
