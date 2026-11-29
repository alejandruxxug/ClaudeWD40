// Upload queue persisted to disk, so pending uploads survive an app restart.
import { readFileSync, writeFileSync, existsSync } from 'node:fs';

export class UploadQueue {
  constructor(send, path = '.upload-queue.json') {
    this.send = send; this.path = path;
    this.items = existsSync(path) ? JSON.parse(readFileSync(path, 'utf8')) : [];
  }
  save() { writeFileSync(this.path, JSON.stringify(this.items)); }
  add(file) { this.items.push({ file, tries: 0 }); this.save(); }
  async flush() {
    for (const item of [...this.items]) {
      try { await this.send(item.file); this.items.splice(this.items.indexOf(item), 1); }
      catch { item.tries += 1; }
      this.save();
    }
  }
}
