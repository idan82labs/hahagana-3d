// Tiles on their way from the graphics card of this thread to the page: as pictures that never leave the graphics card (ImageBitmap of an OffscreenCanvas), or read back as bytes where that does not come through unchanged.
export function createOutput(device, mem, size) {
  let canvas = null, c = null; const TU = GPUTextureUsage, row = Math.ceil(size * 4 / 256) * 256;
  try { canvas = new OffscreenCanvas(size, size); c = canvas.getContext('webgpu'); c.configure({ device, format: 'rgba8unorm', alphaMode: 'opaque', usage: TU.RENDER_ATTACHMENT | TU.COPY_DST }); } catch { c = null; }
  let own = null, ring = []; const self = { size, mode: c ? 'bitmap' : 'bytes',
    /** where to draw the next tile */ view() { if (self.mode === 'bitmap') return c.getCurrentTexture().createView(); own ||= mem.texture({ label: 'tile', size: [size, size], format: 'rgba8unorm', usage: TU.RENDER_ATTACHMENT | TU.COPY_SRC }, size * size * 4); return own.createView(); },
    /** ends the commands and sends them off -> { bitmap } or { bytes, row }; w, h: used part in points */
    async take(enc, w = size, h = size) {
      if (self.mode === 'bitmap') { device.queue.submit([enc.finish()]); const bitmap = canvas.transferToImageBitmap(); await device.queue.onSubmittedWorkDone(); return { bitmap, transfer: [bitmap] }; }
      const b = ring.pop() || mem.buffer(row * size, GPUBufferUsage.MAP_READ | GPUBufferUsage.COPY_DST, 'way back'); enc.copyTextureToBuffer({ texture: own }, { buffer: b, bytesPerRow: row }, [w, h]); device.queue.submit([enc.finish()]); await b.mapAsync(GPUMapMode.READ, 0, row * h); const bytes = b.getMappedRange(0, row * h).slice(0); b.unmap(); ring.push(b); return { bytes, row, transfer: [bytes] };
    },
    /** a picture of random numbers for the page to compare with what arrives */
    async probe() { if (self.mode !== 'bitmap') return null; const px = new Uint8Array(size * size * 4); let s = 1; for (let i = 0; i < px.length; i++) { s = Math.imul(s, 1664525) + 1013904223 | 0; px[i] = (i & 3) === 3 ? 255 : s >>> 24; } device.queue.writeTexture({ texture: c.getCurrentTexture() }, px, { bytesPerRow: size * 4 }, [size, size]); const e = device.createCommandEncoder(), { bitmap } = await self.take(e); return { bitmap, px, transfer: [bitmap, px.buffer] }; } };
  return self;
}
