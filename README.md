# REI SD24-20 — R04 OPT

**Rootcastle Engineering & Innovation | Motion Control Hardware**  
[Rootcastle](https://rootcastle.com) · [Design audit](audit.json) · [Routing report](optimization_summary.json) · [CAM review files](CAM_REVIEW_ONLY_NOT_FOR_FABRICATION/)

![REI SD24-20 optimized two-layer PCB, rendered from actual routed geometry](assets/pcb-layout.svg)

**Engineering prototype — fabrication release on hold.** This repository documents a 24 V nominal bipolar stepper drive design based on the Toshiba TB6600HG. The 2 A phase-current objective is a development target, not a qualified electrical rating. No assembled-board performance or regulatory conformity is claimed.

## A drive designed to be inspected

R04 OPT is a hardware development revision for CNC motion, laboratory automation, and evaluation of stepper-driven mechanisms. It combines an optically coupled STEP/DIR/ENA interface, a dedicated logic supply, configurable microstepping and idle-current control, and accessible diagnostic points. The design retains the TB6600HG power stage while separating the control and motor-side circuitry at the layout level.

The repository contains the editable EDA design, candidate BOM, routing geometry and checks. The PCB illustration is generated directly from routed coordinates; it is not a photograph of assembled hardware.

## Architecture

| Subsystem | R04 design choice |
|---|---|
| Power stage | Toshiba TB6600HG dual H-bridge, PWM current regulation |
| Input interface | Three 6N137 optocouplers with SN74HCT14 signal conditioning |
| Logic supply | Separate R-78HB5.0-0.5 regulator candidate |
| Current sensing | Two 0.22 Ω, 1%, 2 W shunt candidates |
| Current reference | Multi-turn adjustment, bounded in the nominal model; open-fault behavior unresolved |
| Idle control | CD74HCT123 retriggerable timer, approximately 465 ms nominal model |
| Protection | Fuse, series diode and TVS candidates; transient/thermal sizing pending |
| Diagnostics | Seven test points; power, phase index and fault indication |
| Layout | 120 × 85 mm; two copper layers; 1.6 mm nominal substrate assumption |

The control inputs retain the common-anode, 5 V current-sinking interface of the source topology. The signal domains are physically separated in the layout, but no safety-isolation rating is established. The INDEX output indicates translator phase index, not measured shaft rotation.

## Route optimization, measured on the design files

A clearance-constrained geometric cleanup was followed by shared-tree A* rip-up/reroute and exact geometry re-audit. The objective prioritizes fewer vias and wider power copper rather than minimum total trace length alone. The schematic, footprint placement and 193 pad/net assignments are unchanged.

| Metric | R04 baseline | R04 OPT |
|---|---:|---:|
| Routed connection requirements | 137/137 | 137/137 |
| Vias | 75 | **58 (−22.67%)** |
| Trace segments | 1,566 | **1,322 (−15.58%)** |
| Centerline length | 1,824.863 mm | 1,835.416 mm (+0.578%) |
| Maximum power trace width | 1.00 mm | 1.50 mm |
| Power copper wider than 1 mm | 0 mm | 148.582 mm |
| Minimum measured copper spacing | 0.350 mm | 0.350 mm |
| Minimum drill-to-drill gap | 0.506 mm | 0.866 mm |
| Active input/power domain spacing | 5.035 mm | 5.035 mm |

The ten designated ground-return pads form one connected group when the graph is restricted to traces at least 0.85 mm wide and vias at least 0.90 mm in diameter. This is a geometric result, not a current-capacity or impedance measurement. No ground plane has been introduced.

<details>
<summary>Inspect the individual copper layers</summary>

### Front copper
![Front copper](assets/pcb-front.svg)

### Back copper (top view)
![Back copper](assets/pcb-back.svg)

</details>

## Design files

| File | Purpose |
|---|---|
| [PCB layout](REI_SD24_20_R04_ROUTED_DRAFT.kicad_pcb) | Optimized editable KiCad board draft |
| [Schematic](REI_SD24_20_R04.kicad_sch) | R04 logical circuit |
| [BOM](BOM.csv) | Candidate parts and values |
| [Pad-level netlist](pin_netlist.csv) | Electrical connectivity source |
| [Audit](audit.json) | Geometric and serialization checks |
| [Optimization summary](optimization_summary.json) | Baseline comparison and chosen tradeoff |
| [Routing data](routing.json) | Routed coordinate graph |
| [Local footprint library](REI_SD24_R04.pretty/) | Provisional footprints, physical fit unverified |
| [CAM geometry review](CAM_REVIEW_ONLY_NOT_FOR_FABRICATION/) | RS-274X copper/mask/paste/outline and Excellon drill review, not fabrication output |

## Verification boundaries

The continuous-geometry audit reports zero open nets, zero floating copper, zero copper-clearance violations at the 0.25 mm audit threshold, and no board-edge or drill-spacing violations. The measured minimum copper spacing is 0.35 mm. Serialized PCB track and via geometry was independently compared with the routed graph, and all 193 pad/net assignments match the source netlist.

The following are not verified: native KiCad ERC/DRC, symbol-to-footprint UUID synchronization, exact manufacturer land patterns and heat-sink fit, mask/silkscreen rules, ground-return impedance, via and trace current capacity, component thermal derating, current-adjustment open-circuit fault behavior, power-up/down sequencing, protection against motor regeneration, EMC and actual motor operation. The release gate is **HOLD** until these items are resolved and qualified bench tests are completed.

The CAM directory is a review-only export from the routing geometry, not a native fabrication release. Its mask and paste dimensions are provisional; silkscreen is omitted. Every exported primitive and drill was read back by a restricted local parser. A commercial CAM viewer, native DRC and fabricator DFM review have not been performed. Do not submit these files for manufacture.

## Reproducibility

Python 3, NumPy, OpenCV, Shapely 2, Matplotlib and a C++ compiler are required. Start from the preserved baseline routing and PCB. Run:

```sh
python optimize_routes.py
cp routing.json routing_pass1.json
g++ -O3 -shared -fPIC tree_astar.cpp -o tree_astar.so
python reroute_tree.py
cp routing.json routing_pass2.json
python optimize_routes.py routing_pass2.json
python audit_export.py
python finalize_optimized.py
python cam_review.py
python render_repository_assets.py
```

The exported candidate footprints remain provisional. The same procedure is intended for engineering inspection, not an automated manufacturing release.

## Provenance

The circuit architecture is derived from the [NGT Automations NGT0916 reference design (2019)](https://ngtautomation.wordpress.com/2019/02/05/cnc-diy/). The R04 circuit changes and layout optimization are Rootcastle engineering development work. Third-party reference and component documentation remain subject to their respective rights; redistribution and commercial manufacturing permissions for the upstream design have not been verified. The existing repository license is not a grant of third-party rights or a product warranty.

Manufacturer references: [Toshiba TB6600HG](https://toshiba.semicon-storage.com/info/TB6600HG_datasheet_en_20160610.pdf?did=14683&prodName=TB6600HG), [Vishay 6N137](https://www.vishay.com/docs/84732/6n137_vo2601_vo2611.pdf), [TI SN74HCT14](https://www.ti.com/product/SN74HCT14), [TI CD74HCT123](https://www.ti.com/product/CD74HCT123).

---

**ROOTCASTLE ENGINEERING & INNOVATION**  
Hardware design · Embedded systems · Industrial measurement · Motion control  
[https://rootcastle.com](https://rootcastle.com)
