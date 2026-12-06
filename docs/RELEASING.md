# Releasing

[English](#english) · [Bahasa Indonesia](#bahasa-indonesia)

## English

Releases are built and published by [.github/workflows/release.yml](../.github/workflows/release.yml) when a tag
`v*` is pushed. No PyPI token is stored anywhere: PyPI trusts this workflow through Trusted Publishing.

### One-time setup (maintainer)

1. On PyPI, open *Your projects → Publishing → Add a new pending publisher* and enter: project name
   `whos-on-my-wifi`, owner `mansgaming712-hue`, repository `whos-on-my-wifi`, workflow `release.yml`, environment
   `pypi`. (Do this after the GitHub repository has its new name.)
2. On GitHub, *Settings → Environments → New environment* named `pypi`. Optionally require a reviewer, so a tag
   alone can't publish.

### Each release

1. Set `__version__` in `src/whosonmywifi/__init__.py` (for example `0.2.0`) and merge to `main`.
2. Tag that commit and push the tag: `git tag v0.2.0 && git push origin v0.2.0`. A tag with a hyphen
   (`v0.3.0-rc1`) becomes a pre-release.
3. The workflow checks that the tag matches `__version__`, runs every check, builds the wheel, the sdist and
   `wifiwho-windows-x64.exe`, publishes to PyPI and creates the GitHub Release with all files and `SHA256SUMS`.

A version on PyPI can't be replaced. If something is wrong after publishing, release a new patch version.

## Bahasa Indonesia

Rilis dibuat dan dipublikasikan oleh [.github/workflows/release.yml](../.github/workflows/release.yml) setiap ada
tag `v*` yang di-push. Token PyPI nggak disimpan di mana pun: PyPI percaya ke workflow ini lewat Trusted Publishing.

### Setup sekali saja (maintainer)

1. Di PyPI, buka *Your projects → Publishing → Add a new pending publisher*, isi: nama proyek `whos-on-my-wifi`,
   owner `mansgaming712-hue`, repository `whos-on-my-wifi`, workflow `release.yml`, environment `pypi`. (Lakukan
   setelah repo GitHub-nya sudah ganti nama.)
2. Di GitHub, *Settings → Environments → New environment* dengan nama `pypi`. Boleh tambahkan reviewer wajib,
   supaya tag saja nggak bisa langsung publish.

### Tiap rilis

1. Ubah `__version__` di `src/whosonmywifi/__init__.py` (misalnya `0.2.0`), lalu merge ke `main`.
2. Kasih tag di commit itu dan push tag-nya: `git tag v0.2.0 && git push origin v0.2.0`. Tag yang ada tanda
   minusnya (`v0.3.0-rc1`) jadi pre-release.
3. Workflow ngecek tag sama dengan `__version__`, jalanin semua cek, build wheel, sdist dan
   `wifiwho-windows-x64.exe`, publish ke PyPI, lalu bikin GitHub Release berisi semua file dan `SHA256SUMS`.

Versi yang sudah ada di PyPI nggak bisa diganti. Kalau ada yang salah setelah publish, rilis versi patch baru.
