# Release and packaging

A release goes to a stranger's computer: it must load without extra files, must not click, and every derived file must match what is on disk.

## Before any release

- [ ] Gate green: `make_device.py`, `audit_device.py`, `sim_twin.py`, each new check proven red once.
- [ ] `python maxcheck.py --runs 3` OK on the final build (real Max, three cold compiles), with `SCENARIOS` covering every audible control.
- [ ] Labels pass `tools/check_labels.py <Device>.amxd` with no FAIL, and the cold-read test is done (`04-parameters-ui.md`).
- [ ] Frozen: `node freeze-amxd.mjs <Device>.maxpat dist/<Device>.amxd <kind>`. A device with no js, .gendsp or sub-patcher files is already self-contained; freezing it is harmless.
- [ ] Loaded in Live from the `dist` copy, log clean, Live checklist done (`05-testing.md`).
- [ ] Loaded on a second computer that has never had the project folder. This is what catches a missing dependency.
- [ ] Minimum Live version stated. A device built here targets Live 12 with its bundled Max; say so in the README.
- [ ] Name checked: a trademark search and a web search for audio products with the same name.
- [ ] Third-party code, fonts and samples listed with their licences; required notices included.
- [ ] Copy checked against facts: nothing claimed that was not measured, no medical or health claims, no "analog-modelled" unless it is.

## Package layout (flat)

```
<Product> v1.0/
  <Product>/            # the folder inside the zip
    <Product>.amxd
    README.txt          # what it does, install steps, controls in sound terms, version, minimum Live version
    LICENSE.txt
    CHECKSUMS.sha256    # LF line endings so `sha256sum -c` passes
  <Product>.zip
  <Product>.zip.sha256
```

Build it with a script that copies from `dist/`, writes README, LICENSE and CHECKSUMS, zips, writes the zip hash, then **re-opens the zip** and verifies the inner hashes and that the shipped `.amxd` equals `dist`. Derived files (checksums, version numbers in a README, prices in a listing) go stale when sources change: rebuild them from disk with the script, never by hand.

Strip files the host leaves behind before zipping (Live writes `.asd` files beside audio it has opened).

## Install steps to give buyers

1. Unzip.
2. Drag `<Product>.amxd` onto a track in Live, or copy it into the User Library first (`00-setup.md` has the default paths) so it shows in the browser.
3. Requires Ableton Live 12 with Max for Live (included in Suite).

## After release

Record in the project's handoff: version, the first characters of the file hash, where the package lives, what was verified and what is still pending (ears, second computer, macOS). The device's parameter longnames are now frozen: see `04-parameters-ui.md`.

This is general information, not legal advice.
