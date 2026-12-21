# Checks that the browser does not contradict itself: what the HTTP headers say and what
# the SDK reads with JavaScript (navigator.*) must match.
# A real browser matches on its own; a bot has to fake every part separately and often forgets one.
# It does not look at behaviour (keys, mouse): that is the ML model's job.

from models.telemetry import Device

# reasons check() can return; only used internally, never sent to the client
UA_HEADER_MISMATCH = "ua_header_mismatch"   # User-Agent header != navigator.userAgent
PLATFORM_MISMATCH = "platform_mismatch"     # the UA's operating system != navigator.platform
TOUCH_MISMATCH = "touch_mismatch"           # claims to be a phone but the screen is not touch


def _os_from_ua(ua: str) -> str | None:
    """
    Infers the operating system from the user agent.

    Params:
        ua: user agent, e.g. "Mozilla/5.0 (Windows NT 10.0; Win64; x64) ..."
    Returns:
        "windows", "mac", "ios" or "linux" (Android counts as linux), or None if unknown
    """
    # order matters: an iPhone UA also says "like Mac OS X" and an Android UA also says "Linux"
    if "Windows" in ua:
        return "windows"
    if "iPhone" in ua or "iPad" in ua or "iPod" in ua:
        return "ios"
    if "Macintosh" in ua:
        return "mac"
    if "CrOS" in ua:
        return None  # ChromeOS: navigator.platform varies by model, better not to judge it
    if "Android" in ua or "Linux" in ua or "X11" in ua:
        return "linux"
    return None


def _os_from_platform(platform: str) -> str | None:
    """
    Infers the operating system from navigator.platform.

    Params:
        platform: e.g. "Win32", "MacIntel", "iPhone", "Linux x86_64", "Linux armv8l"
    Returns:
        "windows", "mac", "ios" or "linux", or None if unknown
    """
    if platform.startswith("Win"):
        return "windows"
    if platform.startswith("Mac"):
        return "mac"
    if platform.startswith(("iPhone", "iPad", "iPod")):
        return "ios"
    if platform.startswith(("Linux", "Android")):
        return "linux"
    return None


def _is_mobile_ua(ua: str) -> bool:
    """True if the user agent is a phone's (iPhone, or Android with "Mobile")."""
    return "iPhone" in ua or ("Android" in ua and "Mobile" in ua)


def check(ua_header: str | None, device: Device) -> list[str]:
    """
    Looks for contradictions between the request headers and the device the SDK describes.

    Params:
        ua_header: User-Agent header of the HTTP request (None if absent)
        device: meta.device from the telemetry JSON
    Returns:
        list of reasons (UA_HEADER_MISMATCH, ...); empty if everything matches or the SDK sent no UA
    """
    # without navigator.userAgent there is nothing to compare (the ML model will see the missing data)
    if not device.ua:
        return []

    reasons = []

    # 1. the browser fills the header and navigator.userAgent from the same place: they must be identical.
    #    A script (e.g. python-requests) that makes up the telemetry sends its own header
    if ua_header is None or ua_header.strip() != device.ua.strip():
        reasons.append(UA_HEADER_MISMATCH)

    # 2. only compared when the operating system is known on both sides
    ua_os = _os_from_ua(device.ua)
    platform_os = _os_from_platform(device.platform)
    if ua_os and platform_os and ua_os != platform_os:
        reasons.append(PLATFORM_MISMATCH)

    # 3. every real phone has a touch screen
    if _is_mobile_ua(device.ua) and device.max_touch_points == 0:
        reasons.append(TOUCH_MISMATCH)

    return reasons
