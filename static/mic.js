class Capture extends AudioWorkletProcessor {
  constructor() {
    super();
    this.frame = new Float32Array(1024);
    this.pos = 0;
  }
  process(inputs) {
    const channels = inputs[0];
    if (channels?.length) {
      const main = channels.reduce((best, c) =>
        c.reduce((n, v) => n + v * v, 0) > best.reduce((n, v) => n + v * v, 0)
          ? c
          : best,
      );
      for (const x of main) {
        this.frame[this.pos++] = x;
        if (this.pos === this.frame.length) {
          this.port.postMessage(this.frame);
          this.pos = 0;
        }
      }
    }
    return true;
  }
}
registerProcessor("capture", Capture);
