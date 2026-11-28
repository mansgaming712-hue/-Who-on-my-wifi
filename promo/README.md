# Promo video

Source for the Who's On My WiFi promo: a 23-second vertical video (1080×1920) for TikTok / Reels / Shorts in
English and Bahasa Indonesia, plus the short landscape clip that becomes the GIF at the top of the README.
Made with [Remotion](https://remotion.dev). **Fake demo devices only**, the same ones as `wifiwho --demo`.

```bash
cd promo
npm install
npm run studio          # live preview in the browser
npm run render:en       # out/promo-en.mp4
npm run render:id       # out/promo-id.mp4
npm run render:readme   # out/readme-demo.mp4
npm run gif             # docs/img/demo.gif (needs ffmpeg)
```

Files: `src/Promo.tsx` (scenes), `src/Radar.tsx` (the animated network map), `src/ReadmeDemo.tsx` (GIF clip),
`src/strings.ts` (English + Indonesian text), `src/data.ts` (fake devices and colors).

## Remotion license

Remotion is not MIT. It's free for individuals, non-profits and companies with up to 3 employees; bigger
companies need a company license. See [remotion.dev/license](https://www.remotion.dev/license) before you render.
The rest of this repository (everything outside `promo/`) is MIT and doesn't depend on Remotion.

---

**Bahasa Indonesia:** ini sumber video promo (vertikal 1080×1920, versi Inggris dan Indonesia) dan klip GIF buat
README, dibikin pakai Remotion dengan perangkat palsu. Jalankan perintah di atas. Remotion gratis buat perorangan
dan perusahaan sampai 3 karyawan; cek lisensinya di remotion.dev/license.
