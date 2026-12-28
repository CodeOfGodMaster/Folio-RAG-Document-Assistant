import { embed, span } from "./engine.mjs";
let tail = Promise.resolve();
self.onmessage = ({ data: { id, task, arg } }) => {
  tail = tail.then(async () => {
    try {
      self.postMessage({
        id,
        value: await (task === "embed" ? embed : span)(arg),
      });
    } catch (e) {
      self.postMessage({ id, error: true });
    }
  });
};
