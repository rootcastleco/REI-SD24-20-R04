# CAM geometry review only

**DO NOT FABRICATE.** These are actual RS-274X geometry and Excellon drill files for the optimized R04 draft, not a native KiCad fabrication release. They are intended for engineering/CAM review.

The set includes top/bottom copper, top/bottom pad-size mask openings, front paste, outline, and separate plated/non-plated drill files. Native silkscreen rendering is omitted; mask expansion, via tenting, footprint dimensions, stack-up, thermal behavior and electrical safety are unqualified. All coordinates share a board-local lower-left origin. Each exported primitive and drill was read back and compared with the routing model. The restricted reader is not an independent commercial CAM engine. See `cam_readback.json`.

Use KiCad ERC/DRC, verified manufacturer land patterns, a fabricator DFM review and qualified electrical tests before creating an approved fabrication release. R04 current-adjustment open-fault behavior remains unresolved.
