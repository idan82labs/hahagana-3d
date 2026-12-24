// Tiles on their way from the graphics card of this thread to the page, read back as bytes. (Pictures of a WebGPU canvas would save that way, but a browser that fails there takes the graphics of the whole page with it.)
export function createOutput(device, mem, size) {
  const TU = GPUTextureUsage, row = Math.ceil(size * 4 / 256) * 256, own = mem.texture({ label: 'tile', size: [size, size], format: 'rgba8unorm', usage: TU.RENDER_ATTACHMENT | TU.COPY_SRC }, size * size * 4), view = own.createView(), ring = [];
  return { size, /** where to draw a tile */ view,
    /** ends the commands and sends them off -> { bytes, row, transfer }; w, h: used part in points */
    async take(enc, w = size, h = size) {
      const b = ring.pop() || mem.buffer(row * size, GPUBufferUsage.MAP_READ | GPUBufferUsage.COPY_DST, 'way back'); enc.copyTextureToBuffer({ texture: own }, { buffer: b, bytesPerRow: row }, [w, h]); device.queue.submit([enc.finish()]);
      await b.mapAsync(GPUMapMode.READ, 0, row * h); const bytes = b.getMappedRange(0, row * h).slice(0); b.unmap(); ring.push(b); return { bytes, row, transfer: [bytes] };
    } };
}
