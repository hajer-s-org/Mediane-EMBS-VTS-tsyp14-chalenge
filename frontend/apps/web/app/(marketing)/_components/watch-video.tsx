"use client";

import { AnimatePresence, motion } from "framer-motion";
import { Play, X } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { useMessages } from "../../../lib/i18n/locale-provider";
import { defineMessages } from "../../../lib/i18n/messages";
import { EASE } from "./motion";

const messages = defineMessages({
  en: {
    watch: "Watch demo",
    dialog: "Mediane demo video",
    close: "Close video",
  },
  fr: {
    watch: "Voir la démo",
    dialog: "Vidéo de démonstration Mediane",
    close: "Fermer la vidéo",
  },
});

/**
 * "Watch demo" plays the film in a dialog. The file is not in Git: Caddy
 * serves it from deploy/media/ on the VPS and next.config.js forwards
 * /media/ there, so the browser stays on this origin (media-src 'self').
 */
const VIDEO_URL = "/media/mediane-demo.mp4";

export function WatchVideoButton({ className }: { className?: string }) {
  const t = useMessages(messages);
  const [open, setOpen] = useState(false);
  // The dialog is rendered at the page root: the button sits in an animated
  // (transformed) box, which would confine a "fixed" overlay to its own size.
  const [root, setRoot] = useState<Element | null>(null);
  const close = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    if (!open) return;
    close.current?.focus();
    const onKey = (event: KeyboardEvent) =>
      event.key === "Escape" && setOpen(false);
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open]);

  return (
    <>
      <button
        type="button"
        onClick={(event) => {
          setRoot(event.currentTarget.closest(".lp-root") ?? document.body);
          setOpen(true);
        }}
        className={className}
      >
        <span className="grid size-[34px] place-items-center rounded-full border-2 border-[#c9d8fb] text-[var(--lp-blue)]">
          <Play
            size={15}
            fill="currentColor"
            strokeWidth={0}
            className="translate-x-px"
          />
        </span>
        {t.watch}
      </button>
      {root
        ? createPortal(
            <AnimatePresence>
              {open ? (
                <motion.div
                  className="fixed inset-0 z-[70] grid place-items-center bg-[rgba(6,22,49,0.55)] p-4 backdrop-blur-sm"
                  initial={{ opacity: 0 }}
                  animate={{ opacity: 1 }}
                  exit={{ opacity: 0 }}
                  onPointerDown={(event) =>
                    event.target === event.currentTarget && setOpen(false)
                  }
                >
                  <motion.div
                    role="dialog"
                    aria-modal="true"
                    aria-label={t.dialog}
                    initial={{ y: 18, scale: 0.97, opacity: 0 }}
                    animate={{ y: 0, scale: 1, opacity: 1 }}
                    exit={{ y: 12, opacity: 0 }}
                    transition={{ duration: 0.35, ease: EASE }}
                    className="relative w-full max-w-[880px] overflow-hidden rounded-[24px] bg-white shadow-[var(--lp-shadow-float)]"
                  >
                    <button
                      ref={close}
                      type="button"
                      onClick={() => setOpen(false)}
                      aria-label={t.close}
                      className="absolute right-4 top-4 z-10 grid size-10 place-items-center rounded-full bg-white/90 text-[var(--lp-ink)] shadow"
                    >
                      <X size={18} />
                    </button>
                    <video
                      src={VIDEO_URL}
                      controls
                      autoPlay
                      playsInline
                      className="aspect-video w-full bg-black"
                    />
                  </motion.div>
                </motion.div>
              ) : null}
            </AnimatePresence>,
            root,
          )
        : null}
    </>
  );
}
