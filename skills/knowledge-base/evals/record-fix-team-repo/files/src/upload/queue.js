// In-memory upload queue. Items are lost if the app restarts.
export class UploadQueue {
  constructor(send) { this.send = send; this.items = []; }
  add(file) { this.items.push({ file, tries: 0 }); }
  async flush() {
    for (const item of [...this.items]) {
      try { await this.send(item.file); this.items.splice(this.items.indexOf(item), 1); }
      catch { item.tries += 1; }
    }
  }
}
