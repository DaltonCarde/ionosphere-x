"""Pure functions: grade aircraft GPS health and read space weather. No network."""

NIC_OK = 7  # NIC 7+ = position contained within 0.2 nm; lower = degraded
NACP_OK = 8  # NACp 8+ = position error under 0.05 nm; lower = degraded
MAX_AGE_S = 60  # ignore positions older than a minute
XRAY_BAND = "0.1-0.8nm"  # the band flare classes are defined on


def usable(ac):
    """A fresh, direct ADS-B position that reports both GPS-quality numbers."""
    return (
        str(ac.get("type", "")).startswith("adsb")  # MLAT / TIS-B positions carry no real NIC
        and ac.get("nic") is not None
        and ac.get("nac_p") is not None
        and ac.get("lat") is not None
        and ac.get("seen_pos") is not None
        and ac["seen_pos"] <= MAX_AGE_S
        and ac.get("alt_baro") != "ground"  # buildings block GPS at airports: not a sky event
    )


def degraded(ac):
    return ac["nic"] < NIC_OK or ac["nac_p"] < NACP_OK


def summarize_region(aircraft):
    planes = [a for a in aircraft if usable(a)]
    bad = [a for a in planes if degraded(a)]
    return {
        "planes": len(planes),
        "degraded": len(bad),
        "share": len(bad) / len(planes) if planes else None,
        "bad": [
            {k: a.get(k) for k in ("hex", "flight", "lat", "lon", "alt_baro", "nic", "nac_p")}
            for a in bad
        ],
    }


def xray_class(flux):
    """GOES flux in W/m^2 -> flare class like 'B3.7' or 'X1.2'."""
    for letter, base in (("X", 1e-4), ("M", 1e-5), ("C", 1e-6), ("B", 1e-7)):
        if flux >= base:
            return f"{letter}{flux / base:.1f}"
    return f"A{flux / 1e-8:.1f}"


def latest_xray(rows):
    """Newest (time, flux) in the flare-class band."""
    good = [r for r in rows if r.get("energy") == XRAY_BAND and r.get("flux") is not None]
    if not good:
        raise ValueError(f"no {XRAY_BAND} X-ray readings in NOAA feed")
    newest = max(good, key=lambda r: r["time_tag"])
    return newest["time_tag"], float(newest["flux"])


def latest_kp(rows):
    """Newest (time, Kp)."""
    good = [r for r in rows if isinstance(r, dict) and r.get("Kp") is not None]
    if not good:
        raise ValueError("no Kp readings in NOAA feed")
    newest = max(good, key=lambda r: r["time_tag"])
    return newest["time_tag"], float(newest["Kp"])
