import M5
import network
from _espnow import ESPNowBase
from machine import I2C, Pin
from driver.neopixel.ws2812 import WS2812
from struct import unpack
from time import sleep_ms, ticks_diff, ticks_ms

CHANNEL = 6
CHANNEL_FILE = "/flash/joy_channel.txt"
BROADCAST_MAC = b"\xff" * 6
PACKET_PREFIX = 0xA0
ADDRESS = 0x59
BATTERY_REFRESH_MS = 500
RADIO_RETRY_MS = 2000
BATTERY_PRESENT_MIN_MV = 2500
STORAGE_MIN_MV = 3800
STORAGE_MAX_MV = 3900

BACKGROUND = 0x101820
FOREGROUND = 0xF0F4F8
MUTED = 0xA4B2BF
GREEN = 0x69E4A4
ORANGE = 0xFFB76A


def battery_mv(joystick, register):
    try:
        # Give the STM32 time to prepare the selected register after STOP.
        joystick.writeto(ADDRESS, bytes((register,)))
        sleep_ms(2)
        raw = joystick.readfrom(ADDRESS, 2)
        value, = unpack("<H", raw)
        # A repeated START may behave differently on some base firmware.
        if not 500 <= value <= 5000:
            repeated = joystick.readfrom_mem(ADDRESS, register, 2)
            alternate, = unpack("<H", repeated)
            print("BAT 0x{:02X}: stop={} value={} repeated={} value={}".format(
                register, raw, value, repeated, alternate
            ))
            if 500 <= alternate <= 5000:
                value = alternate
        return value if BATTERY_PRESENT_MIN_MV <= value <= 5000 else None
    except OSError as error:
        print("BAT 0x{:02X} I2C error: {!r}".format(register, error))
        return None


def battery_led_color(voltage):
    if voltage is None:
        return (0, 0, 0)
    if voltage < STORAGE_MIN_MV:
        return (20, 0, 0)
    if voltage > STORAGE_MAX_MV:
        return (0, 0, 20)
    return (0, 20, 0)


def draw_battery(lcd, label, y, voltage):
    lcd.setTextColor(MUTED, BACKGROUND)
    lcd.drawString(label, 6, y + 8, lcd.FONTS.DejaVu12)
    mark = ""
    if voltage is not None:
        if voltage < STORAGE_MIN_MV:
            mark = "Lo"
        elif voltage > STORAGE_MAX_MV:
            mark = "Hi"
        else:
            mark = "M"
    lcd.setTextColor(GREEN if mark == "M" else FOREGROUND, BACKGROUND)
    text = "--.--V" if voltage is None else "{:.2f}V".format(voltage / 1000)
    lcd.drawString(text, 29, y + 2, lcd.FONTS.DejaVu24)
    if mark:
        lcd.setTextColor(GREEN if mark == "M" else ORANGE, BACKGROUND)
        lcd.drawString(mark, 106, y + 8, lcd.FONTS.DejaVu12)


def draw_status(lcd, status):
    lcd.setTextColor(GREEN if status == "TX" else ORANGE, BACKGROUND)
    lcd.drawString(status, 6, 5, lcd.FONTS.DejaVu18)
    lcd.setTextColor(MUTED, BACKGROUND)
    channel = "CH {}".format(CHANNEL)
    font = lcd.FONTS.DejaVu12
    lcd.drawString(channel, 122 - lcd.textWidth(channel, font), 8, font)


def start_radio():
    stage = "reset ESP-NOW"
    try:
        radio = ESPNowBase()
        if radio.active():
            radio.active(False)

        stage = "reset WLAN"
        ap = network.WLAN(network.AP_IF)
        sta = network.WLAN(network.STA_IF)
        if ap.active():
            ap.active(False)
        if sta.active():
            sta.active(False)
        sta.active(True)

        stage = "set STA channel {}".format(CHANNEL)
        sta.config(channel=CHANNEL)
        if sta.config("channel") != CHANNEL:
            raise OSError("channel did not change")

        stage = "init ESP-NOW"
        radio.active(True)
        stage = "register broadcast"
        radio.add_peer(BROADCAST_MAC, channel=CHANNEL, ifidx=network.STA_IF)
        print("ESP-NOW TX requested CH={}, actual CH={}".format(
            CHANNEL, sta.config("channel")))
        return radio
    except OSError as error:
        print("ESP-NOW {}: {!r}".format(stage, error))
        return None


def transmit(joystick, radio):
    try:
        lx, ly = unpack("<HH", joystick.readfrom_mem(ADDRESS, 0x00, 4))
        rx, ry = unpack("<HH", joystick.readfrom_mem(ADDRESS, 0x20, 4))
        bl, br, sl, sr = joystick.readfrom_mem(ADDRESS, 0x70, 4)
    except OSError:
        return "I2C ERR", None

    # Keep the existing Core2 packet format.
    packet = bytes((
        PACKET_PREFIX | CHANNEL, lx >> 4, ly >> 4, rx >> 4, ry >> 4,
        bl == 0, br == 0, sl == 0, sr == 0,
    ))
    try:
        radio.send(BROADCAST_MAC, packet, False)
    except OSError:
        return "TX ERR", (lx, ly, rx, ry, bl == 0, br == 0, sl == 0, sr == 0)
    return "TX", (lx, ly, rx, ry, bl == 0, br == 0, sl == 0, sr == 0)


def stick_point(x, y, left):
    offset = 0 if left else 64
    return (
        offset + 12 + min(x, 4095) * 39 // 4095,
        39 + min(y, 4095) * 50 // 4095,
    )


def main():
    global CHANNEL
    try:
        with open(CHANNEL_FILE, "r") as settings:
            saved = int(settings.read().strip())
        if 1 <= saved <= 13:
            CHANNEL = saved
    except (OSError, ValueError):
        pass
    M5.begin()
    lcd = M5.Lcd
    lcd.setTextSize(1)
    joystick = I2C(0, scl=Pin(39), sda=Pin(38), freq=100_000)
    leds = WS2812(io=6, n=2)
    radio = None
    radio_attempt = None
    battery_time = None
    last_leds = None
    voltages = (None, None)
    status = "START"
    controls = None
    page = 0  # Battery by default, press the screen to switch.
    redraw = True
    shown_status = None
    shown_voltages = None
    shown_points = None
    shown_buttons = None
    last_lr = (False, False)
    pending_channel = CHANNEL
    saved_channel = CHANNEL

    while True:
        M5.update()
        if M5.BtnA.wasPressed():
            if page == 2 and pending_channel != saved_channel:
                try:
                    with open(CHANNEL_FILE, "w") as settings:
                        settings.write(str(pending_channel))
                    saved_channel = pending_channel
                except OSError as error:
                    print("Channel save failed:", error)
            page = (page + 1) % 3
            redraw = True

        now = ticks_ms()
        if radio is None and (
            radio_attempt is None or ticks_diff(now, radio_attempt) >= RADIO_RETRY_MS
        ):
            radio_attempt = now
            radio = start_radio()
        if radio is None:
            status, controls = "WIFI ERR", None
            try:
                raw_buttons = joystick.readfrom_mem(ADDRESS, 0x70, 4)
                lr = (raw_buttons[0] == 0, raw_buttons[1] == 0)
            except OSError:
                lr = (False, False)
        else:
            status, controls = transmit(joystick, radio)
            lr = controls[4:6] if controls is not None else (False, False)

        if page == 2:
            change = int(lr[1] and not last_lr[1]) - int(lr[0] and not last_lr[0])
            if change:
                pending_channel = (pending_channel - 1 + change) % 13 + 1
                CHANNEL = pending_channel
                radio = None
                radio_attempt = None
                redraw = True
        last_lr = lr

        if battery_time is None or ticks_diff(now, battery_time) >= BATTERY_REFRESH_MS:
            battery_time = now
            voltages = battery_mv(joystick, 0x60), battery_mv(joystick, 0x62)
            led_colors = tuple(battery_led_color(v) for v in voltages)
            if led_colors != last_leds:
                leds[0], leds[1] = led_colors
                leds.write()
                last_leds = led_colors

        if redraw:
            lcd.fillScreen(BACKGROUND)
            shown_status = None
            shown_voltages = None
            shown_points = None
            shown_buttons = None
            if page == 0:
                lcd.setTextColor(MUTED, BACKGROUND)
                lcd.drawString("STORE 3.80-3.90V", 6, 108, lcd.FONTS.DejaVu12)
            redraw = False

        if page == 0:
            if status != shown_status:
                lcd.fillRect(0, 0, 128, 25, BACKGROUND)
                draw_status(lcd, status)
                shown_status = status
            if voltages != shown_voltages:
                lcd.fillRect(0, 34, 128, 31, BACKGROUND)
                lcd.fillRect(0, 69, 128, 31, BACKGROUND)
                draw_battery(lcd, "B1", 34, voltages[0])
                draw_battery(lcd, "B2", 69, voltages[1])
                shown_voltages = voltages
        elif page == 2:
            if status != shown_status:
                lcd.fillRect(0, 0, 128, 25, BACKGROUND)
                draw_status(lcd, status)
                shown_status = status
            lcd.setTextColor(FOREGROUND, BACKGROUND)
            lcd.drawString("CHANNEL", 6, 38, lcd.FONTS.DejaVu18)
            lcd.drawString(str(CHANNEL), 48, 62, lcd.FONTS.DejaVu24)
            lcd.setTextColor(MUTED, BACKGROUND)
            lcd.drawString("L -     R +", 6, 104, lcd.FONTS.DejaVu12)
        else:
            if controls is None:
                points = None
                buttons = (False, False, False, False)
            else:
                points = (stick_point(controls[0], controls[1], True),
                          stick_point(controls[2], controls[3], False))
                buttons = controls[4:]

            if points != shown_points:
                if shown_points is not None:
                    for x, y in shown_points:
                        lcd.fillCircle(x, y, 7, BACKGROUND)
                if points is not None:
                    lcd.fillCircle(points[0][0], points[0][1], 7, 0x2090FF)
                    lcd.fillCircle(points[1][0], points[1][1], 7, 0xFF4040)
                shown_points = points

            if buttons != shown_buttons:
                for (x, y), pressed in zip(
                    ((9, 9), (118, 9), (9, 118), (118, 118)), buttons
                ):
                    lcd.fillCircle(x, y, 6, GREEN if pressed else BACKGROUND)
                shown_buttons = buttons

        sleep_ms(50)


if __name__ == "__main__":
    main()
