import { useCallback, useEffect, useRef, useState } from "react";
import * as api from "./api";
import { EMPTY_FIELDS, type BillSource, type Item } from "./bills";
import { shrink } from "./photo";

type Upload = Item & { file: File };

function toItem(bill: api.SavedBill): Item {
  return {
    id: bill.id, label: bill.label, state: bill.state, error: bill.error ?? undefined, kept: bill.kept,
    checked: bill.checked, photo: bill.has_photo ? `/api/bills/${bill.id}/photo` : undefined,
  };
}

/** The bills of one month, saved on the server. The browser asks for news while photos are being read. */
export function useSavedBills(month: string, shopGstin: string, needsOpenPage: boolean, onError: (error: Error) => void) {
  const [saved, setSaved] = useState<api.SavedBill[]>();
  const [uploads, setUploads] = useState<Upload[]>([]); // photos on their way to the server
  const [gstr2b, setGstr2b] = useState<string>();
  const changes = useRef(0);
  const nextId = useRef(1);

  const refresh = useCallback(async () => {
    const before = changes.current;
    const page = await api.getMonth(month);
    // If something was changed while this answer was on its way, the answer is already old.
    if (before !== changes.current) return;
    setSaved(page.bills);
    setGstr2b(page.gstr2b ?? undefined);
  }, [month]);

  useEffect(() => {
    refresh().catch(onError);
  }, [refresh, onError]);

  const isWorking = saved?.some((bill) => bill.state === "waiting" || bill.state === "reading") ?? false;
  useEffect(() => {
    if (!isWorking) return;
    // A lost connection for a moment is no problem: the next round tries again.
    const timer = setInterval(() => refresh().catch(() => {}), 2000);
    return () => clearInterval(timer);
  }, [isWorking, refresh]);

  // Online there is no worker in the background, so the open page asks for one photo after the other.
  useEffect(() => {
    if (!isWorking || !needsOpenPage) return;
    let stopped = false;
    (async () => {
      while (!stopped) {
        const { found } = await api.readNextPhoto().catch(() => ({ found: false }));
        if (found) await refresh().catch(() => {});
        else await new Promise((done) => setTimeout(done, 2000)); // all photos wait for the free limit
      }
    })();
    return () => { stopped = true; };
  }, [isWorking, needsOpenPage, refresh]);

  function put(bill: api.SavedBill) {
    changes.current++;
    setSaved((list = []) => (list.some((b) => b.id === bill.id) ? list.map((b) => (b.id === bill.id ? bill : b)) : [...list, bill]));
  }

  async function send(upload: Upload) {
    setUploads((list) => list.map((u) => (u.id === upload.id ? { ...u, state: "uploading", error: undefined } : u)));
    try {
      put(await api.addPhoto(month, upload.label, await shrink(upload.file)));
      setUploads((list) => list.filter((u) => u.id !== upload.id));
    } catch (problem) {
      const error = (problem as Error).message;
      setUploads((list) => list.map((u) => (u.id === upload.id ? { ...u, state: "failed", error } : u)));
    }
  }

  const source: BillSource = {
    items: [...(saved ?? []).map(toItem), ...uploads],
    pauseSeconds: Math.min(...(saved ?? []).filter((b) => b.state === "waiting").map((b) => b.wait_seconds), Infinity),
    needsOpenPage,
    gstr2b,
    check: async (id, fields) => put(await api.correctBill(id, fields)),
    keep: async (id) => put(await api.keepBill(id)),
    remove: async (id) => {
      if (uploads.some((u) => u.id === id)) return setUploads((list) => list.filter((u) => u.id !== id));
      await api.removeBill(id);
      changes.current++;
      setSaved((list) => list?.filter((bill) => bill.id !== id));
    },
    readAgain: async (id) => {
      const upload = uploads.find((u) => u.id === id);
      if (upload) return send(upload);
      await api.readAgain(id);
      await refresh();
    },
    addPhotos: async (files) => {
      const added = files.map((file): Upload => ({ id: `upload-${nextId.current++}`, label: file.name, file, state: "uploading" }));
      setUploads((list) => [...list, ...added]);
      for (const upload of added) await send(upload); // one at a time, for slow connections
    },
    addTyped: async () => {
      const bill = await api.addTyped(month, { ...EMPTY_FIELDS, buyer_gstin: shopGstin });
      put(bill);
      return bill.id;
    },
    addGstr2b: async (file) => {
      await api.saveGstr2b(month, file.name, await file.text());
      changes.current++;
      setGstr2b(file.name);
    },
    report: () => api.getReport(month),
  };
  return { source, isLoaded: saved !== undefined, isUploading: uploads.some((u) => u.state === "uploading") };
}
