//! Sun position for the site and date of CONTRACT section 6. Port of `sun()` in src/render/sky/solar.js (NOAA / Meeus, ±0.01°).
use crate::math::*;

#[derive(Clone, Copy, Debug)]
pub struct Site {
    pub lat: f64,
    pub lon: f64,
    pub tz: f64,
    /// year, month, day
    pub date: (i32, u32, u32),
    /// compass bearing of the building's +x axis, degrees
    pub bearing_x: f64,
}
pub const SITE: Site = Site { lat: 32.7682, lon: 35.0507, tz: 3.0, date: (2026, 4, 21), bearing_x: 152.3 };
static OTHER: std::sync::OnceLock<Site> = std::sync::OnceLock::new();
/// Place and date of another building, for the whole run: before the first picture, and once
pub fn set_site(s: Site) {
    let _ = OTHER.set(s);
}
/// Where this building stands: SITE, if nobody has said anything else
pub fn site() -> &'static Site {
    OTHER.get().unwrap_or(&SITE)
}

#[derive(Clone, Copy, Debug)]
pub struct SunPos {
    /// compass bearing, degrees clockwise from north
    pub azimuth: f64,
    /// apparent elevation (refraction included), degrees
    pub elevation: f64,
}

pub fn julian(hours: f64, s: &Site) -> f64 {
    let (mut y, mut m, d) = (s.date.0, s.date.1 as i32, s.date.2 as f64);
    if m <= 2 {
        y -= 1;
        m += 12;
    }
    let a = (y as f64 / 100.0).floor();
    let b = 2.0 - a + (a / 4.0).floor();
    (365.25 * (y as f64 + 4716.0)).floor() + (30.6001 * (m as f64 + 1.0)).floor() + d + b - 1524.5 + (hours - s.tz) / 24.0
}
fn refraction(el: f64) -> f64 {
    let t = el.to_radians().tan();
    if el > 85.0 {
        0.0
    } else if el > 5.0 {
        (58.1 / t - 0.07 / t.powi(3) + 0.000086 / t.powi(5)) / 3600.0
    } else if el > -0.575 {
        (1735.0 + el * (-518.2 + el * (103.4 + el * (-12.79 + el * 0.711)))) / 3600.0
    } else {
        -20.772 / t / 3600.0
    }
}
/// `hours` = local clock time
pub fn sun(hours: f64, s: &Site) -> SunPos {
    let (sin, cos, tan) = (|x: f64| x.to_radians().sin(), |x: f64| x.to_radians().cos(), |x: f64| x.to_radians().tan());
    let t = (julian(hours, s) - 2451545.0) / 36525.0;
    let l0 = (280.46646 + t * (36000.76983 + t * 0.0003032)).rem_euclid(360.0);
    let m = 357.52911 + t * (35999.05029 - 0.0001537 * t);
    let e = 0.016708634 - t * (0.000042037 + 0.0000001267 * t);
    let c = sin(m) * (1.914602 - t * (0.004817 + 0.000014 * t)) + sin(2.0 * m) * (0.019993 - 0.000101 * t) + sin(3.0 * m) * 0.000289;
    let om = 125.04 - 1934.136 * t;
    let lam = l0 + c - 0.00569 - 0.00478 * sin(om);
    let eps = 23.0 + (26.0 + (21.448 - t * (46.815 + t * (0.00059 - t * 0.001813))) / 60.0) / 60.0 + 0.00256 * cos(om);
    let dec = (sin(eps) * sin(lam)).asin().to_degrees();
    let y = tan(eps / 2.0).powi(2);
    let eot = 4.0 * (y * sin(2.0 * l0) - 2.0 * e * sin(m) + 4.0 * e * y * sin(m) * cos(2.0 * l0) - 0.5 * y * y * sin(4.0 * l0) - 1.25 * e * e * sin(2.0 * m)).to_degrees();
    let ha = (hours * 60.0 + eot + 4.0 * s.lon - 60.0 * s.tz).rem_euclid(1440.0) / 4.0 - 180.0;
    let el = (sin(s.lat) * sin(dec) + cos(s.lat) * cos(dec) * cos(ha)).asin().to_degrees();
    let az = (sin(ha).atan2(cos(ha) * sin(s.lat) - tan(dec) * cos(s.lat)).to_degrees() + 180.0).rem_euclid(360.0);
    SunPos { azimuth: az, elevation: el + refraction(el) }
}
/// compass bearing + elevation (degrees) -> unit vector in three.js world space
pub fn dir_world(azimuth: f64, elevation: f64, s: &Site) -> Vec3 {
    let (a, e) = ((s.bearing_x - azimuth).to_radians(), elevation.to_radians());
    vec3((a.cos() * e.cos()) as f32, e.sin() as f32, (-a.sin() * e.cos()) as f32)
}
