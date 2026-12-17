import time
import random
import board
import neopixel
import microcontroller
from rainbowio import colorwheel
from digitalio import DigitalInOut, Direction, Pull

# =====================================
# HARDWARE
# =====================================

# Solenoid via Adafruit MOSFET driver on pin 12
solenoid = DigitalInOut(board.D12)
solenoid.direction = Direction.OUTPUT
solenoid.value = False

# Buttons: signal (press) pins
button_blue = DigitalInOut(board.A0)
button_yellow = DigitalInOut(board.A1)
button_red = DigitalInOut(board.A2)  # guessed pins - change if wired differently

for button in [button_red, button_blue, button_yellow]:
    button.direction = Direction.INPUT
    button.pull = Pull.UP  # other switch leg goes to GND

# Buttons: light (LED) pins
light_blue = DigitalInOut(board.A3)
light_yellow = DigitalInOut(board.A4)
light_red = DigitalInOut(board.A5)

for light in [light_red, light_blue, light_yellow]:
    light.direction = Direction.OUTPUT
    light.value = False

# WS2812B LED strip on pin 10
TOTAL_PIXELS = 112      # every LED on the physical strip
HIDDEN_PIXELS = 2       # LEDs at the player's end that sit inside the box

strip = neopixel.NeoPixel(
    board.D10,
    TOTAL_PIXELS,
    brightness=1,
    auto_write=False
)


class VisibleStrip:
    """The part of the strip you can actually see.
    Pixel 0 here is the first visible LED (the third LED on the strip).
    The hidden LEDs are always kept off."""

    def __init__(self, strip, hidden):
        self.strip = strip
        self.hidden = hidden

    def __len__(self):
        return len(self.strip) - self.hidden

    def __setitem__(self, index, colour):
        self.strip[index + self.hidden] = colour

    def __getitem__(self, index):
        return self.strip[index + self.hidden]

    def fill(self, colour):
        self.strip.fill(colour)
        for i in range(self.hidden):
            self.strip[i] = (0, 0, 0)

    def show(self):
        self.strip.show()


pixels = VisibleStrip(strip, HIDDEN_PIXELS)
num_pixels = len(pixels)    # number of visible LEDs (110)

# Startup test: red, green, blue, off
for test_colour in [(255, 0, 0), (0, 255, 0), (0, 0, 255), (0, 0, 0)]:
    pixels.fill(test_colour)
    pixels.show()
    time.sleep(0.4)

# =====================================
# COLOURS
# =====================================

RED = (255, 0, 0)
BLUE = (0, 0, 255)
YELLOW = (255, 190, 0)   # more green so it reads clearly as yellow
GREEN = (0, 255, 0)
BLACK = (0, 0, 0)
WHITE = (255, 255, 255)
PURPLE = (200, 0, 255)
ORANGE = (255, 40, 0)    # less green so it reads clearly as orange
PINK = (255, 20, 120)
AQUA = (0, 255, 200)

# Score bar colours, one per full lap of the strip
SCORE_COLOURS = [WHITE, GREEN, PURPLE, ORANGE, PINK, AQUA]

# =====================================
# HIGHSCORE (saved in non-volatile memory)
# =====================================
# microcontroller.nvm survives resets and power loss.
# Layout: 2 bytes "HS" (marks that a score has been saved) + 4 bytes score.
# We only write when a new record is set, so flash wear is not an issue.

HS_MAGIC = b"HS"
HS_START = 0
HS_END = HS_START + 6


def load_highscore():
    try:
        data = bytes(microcontroller.nvm[HS_START:HS_END])
        if data[0:2] == HS_MAGIC:
            return int.from_bytes(data[2:6], "little")
    except Exception as e:
        print("Could not read highscore:", e)
    return 0


def save_highscore(value):
    try:
        microcontroller.nvm[HS_START:HS_END] = HS_MAGIC + value.to_bytes(4, "little")
    except Exception as e:
        print("Could not save highscore:", e)


# Hold all three buttons while the board starts to reset the highscore
if not button_red.value and not button_blue.value and not button_yellow.value:
    save_highscore(0)
    for i in range(3):
        pixels.fill(WHITE)
        pixels.show()
        time.sleep(0.2)
        pixels.fill(BLACK)
        pixels.show()
        time.sleep(0.2)

highscore = load_highscore()
print("Highscore:", highscore)

# =====================================
# COLOUR MIXING
# =====================================
# Every block / shot colour is a combination of the three buttons.
# Each button is one bit, and a colour is just the sum of its buttons.

RED_BIT = 1
BLUE_BIT = 2
YELLOW_BIT = 4

PURPLE_MASK = RED_BIT | BLUE_BIT                  # blue + red
ORANGE_MASK = RED_BIT | YELLOW_BIT                # yellow + red
GREEN_MASK = BLUE_BIT | YELLOW_BIT                # yellow + blue
WHITE_MASK = RED_BIT | BLUE_BIT | YELLOW_BIT      # all three

MASK_COLOURS = {
    RED_BIT: RED,
    BLUE_BIT: BLUE,
    YELLOW_BIT: YELLOW,
    PURPLE_MASK: PURPLE,
    ORANGE_MASK: ORANGE,
    GREEN_MASK: GREEN,
    WHITE_MASK: WHITE,
}

# (colour, seconds until it first appears)
# Red and blue are there from the start.
UNLOCKS = [
    (YELLOW_BIT, 10.0),
    (ORANGE_MASK, 30.0),
    (GREEN_MASK, 60.0),
    (PURPLE_MASK, 120.0),
    (WHITE_MASK, 180.0),
]

# =====================================
# GAME SETTINGS
# =====================================

BLOCK_LENGTH = 5
SHOT_INTERVAL = 0.02

RAMP_DURATION = 120.0   # seconds until max speed is reached

# How long after the first button press we wait for other buttons to join
# in, so that pressing two or three buttons together fires one mixed shot.
CHORD_WINDOW = 0.06

# How long the solenoid stays on for each click (seconds).
# Longer = harder click, but don't go too long or it can overheat.
SOLENOID_PULSE = 0.03

# (value at start, value at max difficulty)
SPAWN_RANGE = (1.0, 0.30)           # seconds between new blocks
MOVE_RANGE = (0.07, 0.025)          # seconds per block step

# Relative spawn weights. Red and blue are always 1.0.
YELLOW_WEIGHT_RANGE = (0.3, 0.0)
MIX_WEIGHT_RANGE = (0.1, 0.3)       # each unlocked mixed colour

# Score animation
SCORE_STEP_DELAY = 0.02     # seconds per LED (for small scores)
SCORE_MAX_DURATION = 6.0    # the fill never takes longer than this
SCORE_FLASHES = 3           # score bar flashes this many times when done
SCORE_FLASH_TIME = 0.15     # on / off time for each flash

# Red "distance to the record" run
RECORD_STEP_DELAY = 0.004   # seconds per LED (very fast)
RECORD_MAX_DURATION = 3.0   # the red run never takes longer than this
SCORE_HOLD = 3.0            # how long the finished result stays lit

# New highscore rainbow
RAINBOW_DURATION = 2.0      # seconds the rainbow spins

# =====================================
# IDLE SETTINGS
# =====================================
# The game waits in idle mode until someone presses a button.

# "Press me": all three button lights double blink every few seconds
IDLE_BLINK_INTERVAL = 5.0   # seconds between double blinks
IDLE_BLINK_ON = 0.12        # how long each blink is on
IDLE_BLINK_GAP = 0.12       # pause between the two blinks

# White comet that runs out to the end of the strip and back
IDLE_SWEEP_INTERVAL = 15.0  # seconds between sweeps
IDLE_SWEEP_STEP = 0.008     # seconds per LED (lower = faster)
IDLE_SWEEP_TAIL = 10        # length of the fading tail in LEDs

# =====================================
# GAME STATE
# =====================================

mode = "idle"           # "idle" or "play"

blocks = []
shots = []
score = 0               # number of blocks spawned
game_over = False

game_start = time.monotonic()
last_spawn = game_start
last_move = game_start
last_shot_move = game_start
introduced = []         # colours that have already appeared this game

previous_red = True
previous_blue = True
previous_yellow = True

pending_mask = 0        # buttons pressed in the current chord window
pending_start = 0.0

solenoid_active = False
solenoid_off_time = 0.0

idle_start = 0.0
next_sweep = 0.0
sweep_start = None      # time the current sweep started, None = no sweep
idle_strip_dirty = True # strip needs clearing in idle


# =====================================
# HELPERS
# =====================================

def difficulty(now):
    """0.0 at the start, 1.0 at full difficulty."""
    return min(1.0, (now - game_start) / RAMP_DURATION)


def lerp(pair, d):
    return pair[0] + (pair[1] - pair[0]) * d


def add_block(position, mask):
    """Add a block, pushing it away from the player until it doesn't
    overlap any other block. Used for normal spawns."""
    moved = True
    while moved:
        moved = False
        for b in blocks:
            if b["position"] < position + BLOCK_LENGTH and b["position"] + BLOCK_LENGTH > position:
                position = b["position"] + BLOCK_LENGTH
                moved = True
    blocks.append({"position": position, "mask": mask})


def add_block_front(position, mask):
    """Add a block at `position`, pushing it towards the player until it
    doesn't overlap any other block. Returns False if it ends up at the
    player's end of the strip (game over)."""
    moved = True
    while moved:
        moved = False
        for b in blocks:
            if b["position"] < position + BLOCK_LENGTH and b["position"] + BLOCK_LENGTH > position:
                position = b["position"] - BLOCK_LENGTH
                moved = True

    blocks.append({"position": position, "mask": mask})
    return position > 0


def reset_game():
    global score, game_over, game_start, last_spawn, last_move
    global last_shot_move, pending_mask

    blocks.clear()
    shots.clear()
    introduced.clear()
    score = 0
    game_over = False
    pending_mask = 0

    now = time.monotonic()
    game_start = now
    last_spawn = now
    last_move = now
    last_shot_move = now


# =====================================
# BUTTONS
# =====================================

def read_new_presses():
    """Returns a mask of the buttons that were pressed down since the
    last call (red = 1, blue = 2, yellow = 4)."""
    global previous_red, previous_blue, previous_yellow

    red_state = button_red.value
    blue_state = button_blue.value
    yellow_state = button_yellow.value

    new_mask = 0

    if not red_state and previous_red:
        new_mask |= RED_BIT

    if not blue_state and previous_blue:
        new_mask |= BLUE_BIT

    if not yellow_state and previous_yellow:
        new_mask |= YELLOW_BIT

    previous_red = red_state
    previous_blue = blue_state
    previous_yellow = yellow_state

    return new_mask


def sync_buttons():
    """Forget presses that happened while we weren't listening."""
    global previous_red, previous_blue, previous_yellow

    previous_red = button_red.value
    previous_blue = button_blue.value
    previous_yellow = button_yellow.value


# =====================================
# BUTTON LIGHTS
# =====================================

def update_lights():
    """Each button lights up while it is held down."""
    light_red.value = not button_red.value
    light_blue.value = not button_blue.value
    light_yellow.value = not button_yellow.value


def set_lights(on):
    light_red.value = on
    light_blue.value = on
    light_yellow.value = on


def lights_off():
    set_lights(False)


# =====================================
# SOLENOID
# =====================================

def click_solenoid():
    """Switch the solenoid on. The main loop switches it off again after
    SOLENOID_PULSE seconds, so the game never has to wait for it."""
    global solenoid_active, solenoid_off_time

    solenoid.value = True
    solenoid_active = True
    solenoid_off_time = time.monotonic() + SOLENOID_PULSE


def update_solenoid(now):
    global solenoid_active

    if solenoid_active and now >= solenoid_off_time:
        solenoid.value = False
        solenoid_active = False


def solenoid_off():
    global solenoid_active

    solenoid.value = False
    solenoid_active = False


# =====================================
# IDLE MODE
# =====================================

def enter_idle():
    global mode, idle_start, next_sweep, sweep_start, idle_strip_dirty

    mode = "idle"
    now = time.monotonic()
    idle_start = now
    next_sweep = now + IDLE_SWEEP_INTERVAL
    sweep_start = None
    idle_strip_dirty = True

    solenoid_off()
    lights_off()
    sync_buttons()


def start_game():
    global mode

    mode = "play"
    lights_off()
    reset_game()


def idle_blink(now):
    """All three button lights double blink every IDLE_BLINK_INTERVAL."""
    phase = (now - idle_start) % IDLE_BLINK_INTERVAL
    first = phase < IDLE_BLINK_ON
    second = IDLE_BLINK_ON + IDLE_BLINK_GAP <= phase < 2 * IDLE_BLINK_ON + IDLE_BLINK_GAP
    set_lights(first or second)


def sweep_position(step):
    """Position on the strip for a given step: out to the end, then back."""
    last = num_pixels - 1
    if step <= last:
        return step
    return 2 * last - step


def idle_sweep(now):
    """White comet with a fading tail, out to the far end and back."""
    global sweep_start, next_sweep, idle_strip_dirty

    if sweep_start is None:
        if now >= next_sweep:
            sweep_start = now
            next_sweep = now + IDLE_SWEEP_INTERVAL
        else:
            # Nothing to show: make sure the strip is dark (only once)
            if idle_strip_dirty:
                pixels.fill(BLACK)
                pixels.show()
                idle_strip_dirty = False
            return

    total_steps = 2 * (num_pixels - 1)
    step = int((now - sweep_start) / IDLE_SWEEP_STEP)

    # Finished once the whole tail has come home too
    if step > total_steps + IDLE_SWEEP_TAIL:
        sweep_start = None
        pixels.fill(BLACK)
        pixels.show()
        return

    pixels.fill(BLACK)

    # Draw the tail first (dimmest), the head last so it's always on top
    for k in range(IDLE_SWEEP_TAIL - 1, -1, -1):
        s = step - k
        if 0 <= s <= total_steps:
            fade = (1.0 - k / IDLE_SWEEP_TAIL) ** 2
            level = int(255 * fade)
            pixels[sweep_position(s)] = (level, level, level)

    pixels.show()
    idle_strip_dirty = True


def update_idle(now):
    idle_blink(now)
    idle_sweep(now)

    # Any button starts a game. The press only wakes the game up,
    # it does not fire a shot.
    if read_new_presses():
        start_game()


# =====================================
# SPAWN BLOCK
# =====================================

def pick_mask(now):
    elapsed = now - game_start
    d = difficulty(now)

    # A colour that has just unlocked always appears first, right away
    for mask, unlock_time in UNLOCKS:
        if elapsed >= unlock_time and mask not in introduced:
            introduced.append(mask)
            return mask

    # Otherwise pick randomly from everything unlocked so far, weighted
    choices = [(RED_BIT, 1.0), (BLUE_BIT, 1.0)]

    for mask, unlock_time in UNLOCKS:
        if elapsed >= unlock_time:
            if mask == YELLOW_BIT:
                choices.append((mask, lerp(YELLOW_WEIGHT_RANGE, d)))
            else:
                choices.append((mask, lerp(MIX_WEIGHT_RANGE, d)))

    total = 0.0
    for mask, weight in choices:
        total += weight

    r = random.random() * total
    for mask, weight in choices:
        r -= weight
        if r <= 0:
            return mask

    return choices[-1][0]


def spawn_block(now):
    global score

    mask = pick_mask(now)
    add_block(num_pixels - BLOCK_LENGTH, mask)

    # Score = number of blocks spawned
    score += 1


# =====================================
# MOVE BLOCKS
# =====================================

def move_blocks():
    global game_over

    for block in blocks:
        block["position"] -= 1
        if block["position"] <= 0:
            game_over = True


# =====================================
# FIRE SHOT
# =====================================

def shoot(mask):
    shots.append({"position": 0, "mask": mask})
    click_solenoid()


# =====================================
# UPDATE SHOTS
# =====================================

def find_block_at(pixel):
    for block in blocks:
        if block["position"] <= pixel < block["position"] + BLOCK_LENGTH:
            return block
    return None


def update_shots():
    global shots, game_over

    active_shots = []

    for shot in shots:

        old_pos = shot["position"]
        new_pos = old_pos + 1
        shot["position"] = new_pos

        # Check the whole path the shot covered (blocks move towards the
        # shot too, so checking only the final pixel can skip over a block)
        hit_block = None
        for p in range(old_pos, new_pos + 1):
            hit_block = find_block_at(p)
            if hit_block is not None:
                break

        if hit_block is not None:

            if shot["mask"] == hit_block["mask"]:
                # Correct colour: destroy block
                blocks.remove(hit_block)
            else:
                # Wrong colour: add a block of the shot's colour
                # IN FRONT of the hit block (closest to the player)
                ok = add_block_front(hit_block["position"] - BLOCK_LENGTH, shot["mask"])
                if not ok:
                    game_over = True

            # shot is used up either way

        elif new_pos < num_pixels:
            active_shots.append(shot)

    shots = active_shots


# =====================================
# DRAW GAME
# =====================================

def draw_game():
    pixels.fill(BLACK)

    for block in blocks:
        colour = MASK_COLOURS[block["mask"]]
        start = int(block["position"])
        for i in range(BLOCK_LENGTH):
            pixel = start + i
            if 0 <= pixel < num_pixels:
                pixels[pixel] = colour

    for shot in shots:
        pixel = int(shot["position"])
        if 0 <= pixel < num_pixels:
            pixels[pixel] = MASK_COLOURS[shot["mask"]]

    pixels.show()


# =====================================
# GAME OVER
# =====================================

def flash_game_over():
    for i in range(5):
        pixels.fill(RED)
        pixels.show()
        time.sleep(0.15)
        pixels.fill(BLACK)
        pixels.show()
        time.sleep(0.15)


def new_highscore_rainbow():
    """Rainbow shoots out from the player, spins along the strip,
    then ends in a white flash."""
    # 1. Fast rainbow wipe from the player outwards
    for i in range(num_pixels):
        pixels[i] = colorwheel((i * 256 // num_pixels) & 255)
        if i % 2 == 0:
            pixels.show()
    pixels.show()

    # 2. Spin the rainbow along the strip
    end = time.monotonic() + RAINBOW_DURATION
    offset = 0
    while time.monotonic() < end:
        for i in range(num_pixels):
            pixels[i] = colorwheel((i * 256 // num_pixels + offset) & 255)
        pixels.show()
        offset = (offset + 12) & 255

    # 3. White flash, then dark
    pixels.fill(WHITE)
    pixels.show()
    time.sleep(0.12)
    pixels.fill(BLACK)
    pixels.show()
    time.sleep(0.3)


def score_colour(i):
    """Colour of score LED number i (0-based): changes every full lap."""
    return SCORE_COLOURS[(i // num_pixels) % len(SCORE_COLOURS)]


def draw_score_bar(points):
    """Draw how the strip looks once the score fill has finished."""
    pixels.fill(BLACK)
    for i in range(max(0, points - num_pixels), points):
        pixels[i % num_pixels] = score_colour(i)


def show_score(points, record):
    """1. Fill the strip from the player outwards, one LED per point.
       2. Flash the finished score bar.
       3. Run red LEDs very fast from the score up to the record. Each time
          the red reaches the end of the strip, the strip clears and the red
          starts again from the player, until the record is reached."""
    pixels.fill(BLACK)
    pixels.show()

    # --- 1. Fill ---
    if points > 0:
        # Short scores fill at a relaxed pace, long scores speed up so the
        # whole animation never takes longer than SCORE_MAX_DURATION
        delay = min(SCORE_STEP_DELAY, SCORE_MAX_DURATION / points)

        for i in range(points):
            pixels[i % num_pixels] = score_colour(i)
            pixels.show()
            time.sleep(delay)

    # --- 2. Flash the score ---
    for f in range(SCORE_FLASHES):
        time.sleep(SCORE_FLASH_TIME)
        pixels.fill(BLACK)
        pixels.show()
        time.sleep(SCORE_FLASH_TIME)
        draw_score_bar(points)
        pixels.show()

    # --- 3. Red run up to the record ---
    gap = record - points
    if gap > 0:
        time.sleep(0.3)
        delay = min(RECORD_STEP_DELAY, RECORD_MAX_DURATION / gap)

        for i in range(points, record):
            pos = i % num_pixels
            if pos == 0:
                # Reached the end of the strip: clear and start a new lap
                pixels.fill(BLACK)
            pixels[pos] = RED
            pixels.show()
            time.sleep(delay)

    time.sleep(SCORE_HOLD)


# =====================================
# MAIN LOOP
# =====================================

enter_idle()

while True:

    now = time.monotonic()

    # ---------------------------------
    # SOLENOID OFF TIMER
    # ---------------------------------

    update_solenoid(now)

    # ---------------------------------
    # IDLE: wait for a player
    # ---------------------------------

    if mode == "idle":
        update_idle(now)
        time.sleep(0.002)   # small rest, idle doesn't need full speed
        continue

    # ---------------------------------
    # PLAY
    # ---------------------------------

    d = difficulty(now)

    update_lights()

    # Collect presses for a very short moment, then fire ONE shot made
    # from everything that was pressed (red+yellow = orange, etc.)
    new_mask = read_new_presses()

    if new_mask:
        if pending_mask == 0:
            pending_start = now
        pending_mask |= new_mask

    if pending_mask and now - pending_start >= CHORD_WINDOW:
        shoot(pending_mask)     # also clicks the solenoid
        pending_mask = 0

    # Spawn blocks
    if now - last_spawn >= lerp(SPAWN_RANGE, d):
        spawn_block(now)
        last_spawn = now

    # Move blocks
    if now - last_move >= lerp(MOVE_RANGE, d):
        move_blocks()
        last_move = now

    # Move projectiles
    if now - last_shot_move >= SHOT_INTERVAL:
        update_shots()
        last_shot_move = now

    # ---------------------------------
    # GAME OVER
    # ---------------------------------

    if game_over:
        solenoid_off()      # never leave it on during the animations
        lights_off()

        # New record? Save it before the animations, so it's stored even
        # if the power is cut while the score is showing
        new_record = score > highscore
        if new_record:
            highscore = score
            save_highscore(highscore)
            print("New highscore:", highscore)

        if new_record:
            new_highscore_rainbow()     # replaces the red game-over flash
        else:
            flash_game_over()

        # On a new record, highscore == score, so no red run is shown
        show_score(score, highscore)

        # Back to waiting for the next player
        enter_idle()
        continue

    # ---------------------------------
    # RENDER
    # ---------------------------------

    draw_game()