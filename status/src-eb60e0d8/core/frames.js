// B frame (metres, z up) <-> three.js world (Y up). See CONTRACT.md section 1.
import * as THREE from 'three';
export const b2three = (x, y, z = 0, out = new THREE.Vector3()) => out.set(x, z, -y);
export const three2b = v => [v.x, -v.z, v.y];
/** plan rotation (deg CCW about z) -> three.js rotation.y (rad) */
export const rot2y = deg => deg * Math.PI / 180;
export const X_BEARING = 152.3;
/** compass bearing (deg) of a three.js direction */
export const bearing = d => { const a = X_BEARING - Math.atan2(-d.z, d.x) * 180 / Math.PI; return (a % 360 + 360) % 360; };
/** three.js unit vector of a compass bearing + elevation (deg) */
export const fromBearing = (b, el = 0, out = new THREE.Vector3()) => { const a = (X_BEARING - b) * Math.PI / 180, e = el * Math.PI / 180; return out.set(Math.cos(a) * Math.cos(e), Math.sin(e), -Math.sin(a) * Math.cos(e)); };
