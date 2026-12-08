aibo2_driver
============

ROS2 driver for the [aibo-sdk](../../../aibo-sdk)-based aibo2 robot. Bridges
standard ROS teleop/navigation/perception/audio interfaces to aibo-sdk's own
topics/services/actions, so existing ROS tooling (rviz2, `ros2 topic pub
/cmd_vel`, `opencv_apps`/`ros_speech_recognition`/`sound_play` consumers)
works against aibo2 largely unmodified.

Not to be confused with [`aibo_driver`](../aibo_driver) (no `2`), a separate,
unrelated ROS1-only package for the original (non-SDK) aibo, kept in this
same `jsk_aibo_robot` directory for historical reasons. The two packages
never build together: `aibo_driver/COLCON_IGNORE` keeps colcon from ever
looking at it, and its own `package.xml` (`<buildtool_depend>catkin</buildtool_depend>`,
no `ament_cmake`) keeps `catkin build`/`catkin_make` from touching
`aibo2_driver`.

Build
-----

```
$ colcon build --packages-select aibo2_driver
```

Depends on a handful of packages that aren't `rosdep`-resolvable and are
vendored straight into this workspace's `src/` (see each one's own README/
CMakeLists.txt comment for why and how): `opencv_apps` (upstream has no
ROS2-targeting apt package for every distro; vendored, nodelets disabled --
only its message definitions are built, see `OPENCV_APPS_BUILD_NODELETS` in
its `CMakeLists.txt`), `speech_recognition_msgs` (apt-installable on some
distros/channels, not all -- check before assuming it needs vendoring),
`sound_play_msgs` (same caveat).

Run
---

```
$ ros2 launch aibo2_driver aibo2_driver.launch.py
```

Two processes:

- `scripts/aibo2_driver` -- hosts every bridge below as a separate
  `rclpy.node.Node` instance under one `MultiThreadedExecutor` (see that
  file's own docstring for why multi-threaded, not the default spin()). It
  spins with a manual `spin_once` loop, not `executor.spin()`, catching
  and logging any exception a single node's callback raises instead of
  letting it kill the whole process -- confirmed this was a real failure
  mode, not theoretical: a bug in `cmd_vel_bridge` once took down object/
  human recognition and audio playback with it, with the log giving no
  hint that `cmd_vel_bridge` was the actual culprit. Verified the
  hardening itself with a standalone two-node test (one node's callback
  always raising, the other's a plain counter): the counter kept
  incrementing the whole run.
- `scripts/status_dashboard.py` -- a separate process (own `rclpy.init()`,
  not one of the Node instances above), summarizing CPU/GPU/temperature/
  battery/subsystem/sensor-stream health onto `/diagnostics`; see
  "Status dashboard" below.

Launch arguments:

| arg | default | meaning |
|---|---|---|
| `language` | `ja-JP` | speech recognition language, passed to `language_bridge` -> `/perception/speech/switch_language` at startup |
| `spinal_reflex` | `true` | enable/disable aibo-sdk spinal reflex at startup, passed to `spinal_reflex_bridge` -> `/intention/spinal_reflex/enable` |
| `idling_motion` | `true` | enable/disable aibo-sdk idling motion at startup, passed to `idling_motion_bridge` -> `/intention/motion_sommelier/enable` |

Other per-bridge parameters (not currently exposed as launch args, set via
`-p` if running a bridge standalone, e.g. for debugging): see each module's
own docstring under `src/aibo2_driver/`.

Software reset / reboot
------------------------

If a sensor subsystem (`/system/diagnostics` shows one of `head_camera`/
`head_depth_sensor`/`head_imu`/etc as `no data for Ns`, usually with a
matching stalled stream in `sensor_bridge/diagnostics`) never recovers
and it looks like it died at or near startup, the fix is a software reset
via `/behavior/power_controller/change_power_state`
(`power_controller_msgs/action/ChangePowerState`):

```
# Full reboot
$ ros2 action send_goal /behavior/power_controller/change_power_state \
    power_controller_msgs/action/ChangePowerState \
    "{header: {seq_id: 'reset1'}, action: 'to_reboot'}"

# Power-cycle just the body/motion-processor (lighter, for motor/servo issues
# specifically rather than a sensor/perception issue)
$ ros2 action send_goal /behavior/power_controller/change_power_state \
    power_controller_msgs/action/ChangePowerState \
    "{header: {seq_id: 'reset1'}, action: 'mp_reboot'}"
```

Neither call returns completion over the action (`to_reboot`/`mp_reboot`
power the relevant part off entirely rather than reporting back), so the
goal just gets accepted and the robot goes down from there -- watch for it
coming back up rather than waiting on the action result. There's no
software-only way to recover a subsystem that's been dead since startup
short of this; aibo-sdk's own `recovery_action`/`desired_error_recovery_action`
fields (see `/cognition/body_state_cognizer/body_state`,
`/control/mp_handler/error`) tell you which of `UserReboot`/`SystemReboot`/
`MPReboot`/`Recovery` it thinks is needed, when available.

If the robot doesn't come back on its own after `to_reboot`, the hardware
fallback (per aibo-sdk's own setup-tool docs) is: place it on its charging
station, press and hold the power button to shut it down, then start it
again.

Bridges (`src/aibo2_driver/*.py`)
---------------------------------

| module | bridges | notes |
|---|---|---|
| `cmd_vel_bridge.py` | `/cmd_vel` (Twist) -> `/control/motion_integrator/{move_go_straight,move_turn_gravity,move_slalom}` | re-issues a short move every tick to fake continuous teleop; bypasses cliff/obstacle safety monitoring, short supervised use only |
| `nav2_bridge.py` | `/goal_pose`, `/move_base_simple/goal` (PoseStamped) -> `/behavior/move_controller/navigate_to_pose` | rviz2's "2D Nav Goal"; the safety-monitored path for goal-directed motion |
| `approach_bridge.py` | `/approach_target` (String, a recognizer class name) -> `/behavior/approach_object/approach_object` | high-level "walk up to the nearest X"; finds and follows the target, searches automatically if not yet visible |
| `posture_bridge.py` | `/posture_target` (String, e.g. `Sit`/`Stand`/`LieDown`/`Recovery`) -> `/behavior/motion_sequencer/change_posture` | posture change is an action (`ChangePosture`), not a plain topic, so this exposes it as one (same pattern as `approach_bridge.py`); accepts either a `posture` name (static pose) or `feature` name (transition/mode, e.g. `Recovery` -- there's no separate "recover from a fall" command, this *is* it) and fills whichever field the name matches |
| `look_at_bridge.py` | `/look_at_point`, `/clicked_point` (PointStamped) -> `/behavior/neck_controller/move_neck` | rviz2's "Publish Point"; turns the head/eyes toward a point (POSITION target only, not OBJECT/PERSON tracking by uuid) |
| `language_bridge.py` | `language` param -> `/perception/speech/switch_language` | one-shot call at startup only; not re-callable without restarting the bridge |
| `attention_bridge.py` | `audio_sense` param (default `STBY`) -> `/intention/attention_orchestrator/set_profile` | one-shot at startup only; without this the mic is not actually listening and `voice_audio_bridge`/`speech_recognition_bridge` receive only near-silent noise |
| `spinal_reflex_bridge.py` | `spinal_reflex` param (default `True`) -> `/intention/spinal_reflex/enable` (`spinal_msgs/srv/SpinalEnable`) | one-shot at startup, retries until the service is up; `spinal_reflex_exclude_system_reaction` param (default `True`, only meaningful when disabling) keeps cuddle pick-up/put-down posture transitions running even with the reflex off |
| `idling_motion_bridge.py` | `idling_motion` param (default `True`) -> `/intention/motion_sommelier/enable` (`motion_sommelier_msgs/srv/EnableIdlingMotion`) | one-shot at startup, retries until the service is up |
| `voice_audio_bridge.py` | `/perception/voice/extracted_voice` (aibo-sdk) -> `/audio` (`audio_common_msgs/AudioData`) | feeds aibo's own mic audio to `ros_speech_recognition` |
| `object_recognition_bridge.py` | `/perception/object/object` -> `~/detections` (`opencv_apps/DetectionArrayStamped`) | normalized coords converted to pixels using the message's own `camera_info` |
| `human_recognition_bridge.py` | `/perception/human/human_pose` -> `~/faces` (`opencv_apps/FaceArrayStamped`), `~/skeletons` (`opencv_apps/SkeletonArrayStamped`) | body skeleton only -- aibo-sdk's hand keypoints are 3D-only, no 2D list to convert |
| `speech_recognition_bridge.py` | `/perception/speech/transcript` -> `speech_to_text` (`speech_recognition_msgs/SpeechRecognitionCandidates`) | same default topic name as `ros_speech_recognition`'s own node, for drop-in use; only final (`is_complete`) results |
| `audio_play_bridge.py` | `robotsound` topic + `sound_play` action (`sound_play_msgs`) + `audio` topic (`audio_common_msgs/AudioData`) -> aibo-sdk's `/system/audio_ctrl/*` | `sound_play`-compatible; `SAY` is NOT supported (aibo has no onboard TTS -- synthesize to a WAV yourself, e.g. with VOICEVOX, and send `PLAY_FILE`, or pipe raw WAV bytes to `audio`) |
| `diagnostics_bridge.py` | `/system/diagnostics`, `/system/sensor_bridge/diagnostics` (`DiagnosticArray`), `/behavior/approach_object/status`, `/behavior/move_controller/status` (`DiagnosticStatus`) -> merged `/diagnostics` | no type conversion -- aibo-sdk already publishes standard `diagnostic_msgs`, just not on one conventional topic; see Dashboard section below for viewing it |
| `battery_watchdog.py` | `/system/battery_state` (`sensor_msgs/BatteryState`) -> `/system/audio_ctrl/play` (bark) + `/approach_target` (String, `aii_charging_stand`) | reacts only on a downward *crossing* of `low_threshold` (default 30%, barks+WARN) / `critical_threshold` (default 10%, barks+ERROR+walks back to the dock via `approach_bridge.py`'s own auto-search); resets both and cancels any in-progress approach once `power_supply_status` reports CHARGING/FULL again |

CLI samples for the newer bridges above (no `sample/` script yet, these are
one-liners already):

```
# spinal_reflex_bridge.py / idling_motion_bridge.py -- check current state
$ ros2 service call /intention/spinal_reflex/get_state spinal_msgs/srv/GetSpinalState "{}"
$ ros2 service call /intention/motion_sommelier/get_state motion_sommelier_msgs/srv/GetIdlingMotionState "{}"

# ...or set it directly, bypassing the bridge/launch args entirely
$ ros2 service call /intention/spinal_reflex/enable spinal_msgs/srv/SpinalEnable "{enable: false, exclude_system_reaction: true}"
$ ros2 service call /intention/motion_sommelier/enable motion_sommelier_msgs/srv/EnableIdlingMotion "{enable: false}"

# battery_watchdog.py -- watch the real reading it reacts to
$ ros2 topic echo /system/battery_state
```

Status dashboard (`scripts/status_dashboard.py`)
-------------------------------------------------

A separate process (own `rclpy.init()`, node name `status_diagnostics`),
not one of the bridges above -- it only *observes*, no side effects, safe
to restart any time independently of `aibo2_driver` itself. Launched
together with `aibo2_driver.launch.py` (second `Node` entry), or run
standalone:

```
$ ros2 run aibo2_driver status_dashboard.py
```

| subscribes to | type | aibo-sdk side | what it does with it |
|---|---|---|---|
| `/system/resource_status` | `system_status_msgs/msg/ResourceStatus` | CPU%, GPU%, SoC temperature, thermal_throttled, 1Hz | separate `cpu usage`, `gpu usage`, `throttled`, `temperature soc` statuses |
| `/cognition/vital_cognizer/vital_info` | `vital_msgs/msg/VitalInfo` | battery_info (battery%, AC/charging/full) + pm_thermal_info (main board/charger terminal/charger board/battery cell temperature) | `battery` status (message is the literal `%`) + `temperature main_board`/`temperature charger_terminal`/`temperature charger_board`/`temperature battery` statuses |
| `~/.api_app/system_history.csv` (file, not a topic) | - | `api_app`'s own ~1/min log | network_drop_percent only now (folded into `battery`'s values; battery% itself comes from VitalInfo above instead, much fresher than this file's ~1/min figure) |
| `/system/diagnostics` | `diagnostic_msgs/msg/DiagnosticArray` | aibo-sdk's own subsystem alive/dead (autonomy/navigation/head_camera/...) | `subsystems` status -- authoritative, no heuristics; message is aibo-sdk's own per-entry text verbatim for anything not OK (e.g. `head_camera: no data for 581.7s`), not a generic "N dead" |

No sensor_bridge summary here (tried it, dropped it -- `diagnostics_bridge.py`
already merges the raw per-stream `sensor_bridge/diagnostics` entries onto
`/diagnostics` directly, each with its own real fps/demand message, which
said more than a summarized active/idle/stalled count did).

Publishes all of the above as separate `DiagnosticStatus` entries
(color-coded OK=green/WARN=yellow/ERROR=red by any standard diagnostics
viewer) onto the conventional `/diagnostics` topic -- the same topic
`diagnostics_bridge.py` merges onto, so both show up together in one place.
Thresholds: WARN at 85% CPU/GPU or 90C SoC, ERROR at 97% CPU/GPU or 97C SoC
or `thermal_throttled=true` -- the other four temperatures (main board/
charger terminal/charger board/battery cell) have no established safe range
yet, so they're informational only (always OK), not alarmed on. Also logs a
one-line INFO summary roughly once a minute.

CLI samples:

```
# watch everything this node publishes, live
$ ros2 topic echo /diagnostics

# just this node's own statuses (not diagnostics_bridge.py's raw merge)
$ ros2 topic echo /diagnostics | grep -A4 "name: 'cpu usage'\|name: 'temperature\|name: battery\|name: subsystems"

# the underlying real-time readings, unprocessed
$ ros2 topic echo /system/resource_status
$ ros2 topic echo /cognition/vital_cognizer/vital_info
```

See "Dashboard (rqt)" below for viewing `/diagnostics` graphically
(`rqt_runtime_monitor`, or `rqt_robot_monitor` + `diagnostic_aggregator`).

`sample/`
---------

Standalone scripts exercising one aibo-sdk API at a time, for trying
techniques out -- not part of the main `aibo2_driver` process above, and not
meant for production use.

- `sample_cmd_vel.py` -- exercises `cmd_vel_bridge` by publishing `/cmd_vel`
  directly (`./sample_cmd_vel.py --angular 0.5 --duration 3`).
- `sample_nav2.py` -- exercises `nav2_bridge` by publishing a single
  `/goal_pose` (`./sample_nav2.py 1.0 0.5 --yaw 1.57`).
- `sample_approach.py` -- exercises `approach_bridge` by publishing a single
  `/approach_target` (`./sample_approach.py Person`, or `""` to cancel).
- `sample_look_at.py` -- exercises `look_at_bridge` by publishing a single
  `/look_at_point` (`./sample_look_at.py 0.5 0.0 0.0`).
- `sample_speak.py` -- exercises `audio_play_bridge`'s `robotsound` topic:
  plays a WAV file (`--wav`) or a built-in system sound category (default
  `bark`) without needing one.
- `sample_bark.py` -- plays aibo-sdk's 3 built-in voice categories (`bark`/
  `whine`/`yap`, per `docs/api/content-values/sound-categories.md`) straight
  through `/system/audio_ctrl/play`, no bridge in between -- different from
  `sample_speak.py`, which goes through `audio_play_bridge`.
- `sample_recognition_view.py` -- overlays `object_recognition_bridge`/
  `human_recognition_bridge` output on the live head camera feed and always
  republishes the annotated frame both on `/recognition_view/image`
  (`sensor_msgs/Image`, for `rqt_image_view`) and, re-encoding the same
  already-decoded frame (cheap), `/recognition_view/image/compressed`
  (`sensor_msgs/CompressedImage`, JPEG -- for a lower-bandwidth remote
  view, e.g. over the robot's own network link); also opens a `cv2.imshow`
  window unless `--no-display`, and `--save-dir` additionally writes frames
  to disk. A Skeleton's keypoints above `KEYPOINT_PRESENCE_THRESHOLD` are
  drawn connected along `SKELETON_BONES` (standard COCO/OpenPose limb
  topology), as well as individual dots -- originally only the dots were drawn, which
  read as a scatter of unconnected joints rather than a recognizable
  skeleton; confirmed fixed with a synthetic `Skeleton` fed straight through
  `_draw_skeleton()` (full-body and upper-body-only/legs-not-detected cases),
  not yet re-confirmed against a live person on the real robot.
  If object/human detections themselves are empty (nothing drawn, boxes
  included), that's almost always because aibo-sdk's own detector currently
  sees nothing recognizable, not a bug here -- confirmed once by checking
  `/perception/object/object`/`/perception/human/human_pose` (aibo-sdk's raw
  output, upstream of this bridge) directly for tens of consecutive empty
  messages, and separately confirming the drawing code itself works by
  publishing a synthetic `Detection`/`Skeleton` straight onto
  `/object_recognition_bridge/detections`/`human_recognition_bridge`'s topics
  and seeing it render.
- `sample_voice_audio.py` -- exercises `voice_audio_bridge` by listening on
  `/audio` for `--duration` seconds and reporting what arrives (talk near the
  robot while it runs); `--wav-out` also saves the received PCM so you can
  listen back.
- `sample_speech_recognition.py` -- exercises `speech_recognition_bridge` by
  listening on `speech_to_text` for `--duration` seconds and printing each
  final transcript (talk near the robot while it runs).

Dashboard (rqt)
---------------

No single new dashboard node -- stock rqt plugins cover everything needed
(cmd_vel, the annotated camera feed, `/diagnostics`, and ad-hoc one-shot
publishing of command topics), so no custom plugin lives in this package
any more (an earlier `AiboDashboard` plugin covering the same buttons plus
semantic sensor events was removed once `rqt_publisher`/`rqt_topic` turned
out to cover the same ground with no code of our own to maintain; see
"Buttons: is there an existing plugin for this?" below):

- **Robot Tools > Robot Steering** (`rqt_robot_steering`) -- cmd_vel, topic defaults to `/cmd_vel` already (`cmd_vel_bridge`).
- **Visualization > Image View** (`rqt_image_view`) -- the annotated camera feed, topic defaults to `/recognition_view/image` already.
- **Robot Tools > Runtime Monitor** (`rqt_runtime_monitor`) -- merged `/diagnostics` (`diagnostics_bridge.py`,
  bridges table above), no extra setup needed.
- **Topics > Message Publisher x4** (`rqt_publisher`, 4 separate plugin
  instances, same way multiple `Image View`s would be added) -- one row per
  command, grouped like the official aibo app's own categories, each
  instance a separately-titled dock/tab so each category is its own panel
  rather than one long scrollable list:
  - **Posture** (`/posture_target` via `posture_bridge.py`): `Sit`/`Stand`/
    `LieDown`/`Beg`/`Recovery`. Left out as too narrow/situational for a
    casual button: the partial-stance variants (`Stand_FL`/`_FR`/`_HL`/
    `_HR`), the cuddle-mode transitions (`Cuddle`/`CuddleRecovery`/
    `CuddleToStand`, normally triggered by actually picking the robot up,
    not by a button), and `Relax`/`Off` (puts the motors limp -- a
    one-click way to make a standing robot fall over, not something worth
    a stray click).
  - **Locomotion** (`/control/motion_integrator/*`, same topics
    `cmd_vel_bridge.py` uses): walk forward/backward, turn left/right,
    stop (normal), emergency stop (`Stop.mode=EMERGENCY`). Left out:
    `change_gait`/`change_speed`/`move_twist`/`move_position`/`move_slalom`
    (parameter tuning or continuous-control topics, not one-shot "do this"
    buttons).
  - **Interaction**: approach person/cancel (`/approach_target`, as
    before) plus two more targets from aibo-sdk's own object categories
    (`docs/api/api.md`'s `ApproachObject.target_class_name` confirms these
    match `/perception/object/object`'s `category` values directly, e.g.
    `"aibo_dice"`): `aibo_pinkball` (fetch-the-ball demo) and
    `aii_charging_stand`; plus look-at ahead/left/right
    (`/look_at_point`, extending the one preset row to show the neck
    actually turning, not just holding one fixed gaze).
  - **Audio**: unchanged from before -- all `PlayRequest` categories plus
    speak-via-bridge (see below for the category list and the
    `growl`/`barkHappy` findings). Nothing new found worth adding: the one
    other audio-side command, `/system/audio_ctrl/stop`, needs the
    specific `request_id` of whatever's currently playing to target it,
    which a static preset row can't supply generically.

  Each category can still be tweaked (a different distance, a different
  category/text) and re-fired without touching code; see "Buttons: is
  there an existing plugin for this?" below for why no custom subclass was
  needed. New dock widgets added to a perspective with no prior saved
  position for them just get placed wherever Qt's default policy puts
  them (confirmed: it picked reasonable spots, no manual rearranging
  needed in testing here, though your own window size/arrangement may
  differ -- `Perspectives > Export` over the same file again if you move
  things and want to keep it).
- **Topics > Topic Monitor** (`rqt_topic`) -- for watching any other topic
  ad-hoc alongside the above; whatever gets checked here persists across
  reloads (patched upstream, see "Buttons: is there an existing plugin for
  this?" below). Ships pre-checked on a small curated set of *semantic*
  (cognition-layer, human-readable) topics rather than raw per-frame
  perception, picked over the much larger `/cognition/*`/`/perception/*`
  list aibo-sdk actually exposes (see `api.md`'s topic table): `speech_to_text`
  (final transcripts), `/cognition/stimulation_cognizer/stimulation_info`
  (the unified "stimulus" event feed -- human/object/speech/cuddle/touch/
  sound/shown-object/gesture/voice all in one topic, `type` selects which
  `*_stimulation` sub-field is filled), `/intention/ego/decision` (what
  Ego's autonomous behavior currently is and why: `goal`/`motivation`/
  `emotion`/`trigger_situation`/`source`), and
  `/cognition/body_state_cognizer/body_state` (current `posture`/
  `cuddle_mode`/`relax_mode`/`is_biting` at a glance -- the same posture
  names `posture_bridge.py`'s rows above command). Left off this curated
  list to keep it lean -- all still visible and checkable ad hoc in the
  same tree, nothing here is hidden: the per-frame `/perception/*` topics
  (raw/high-rate, already summarized into `recognition_view`'s overlay or
  the above), the narrower single-purpose cognizer topics whose events
  `stimulation_info` already surfaces in less detail but in one place
  (`tactile_interaction`, `gesture_intent`, `human_interaction_info`), and
  the map/occupancy-grid topics (point-cloud-shaped, not something a tree
  view reads usefully).

All of these are already arranged and saved as `resource/aibo2_dashboard.perspective`,
so the whole thing comes up in one window with one command (plus the
image-overlay publisher, which is a separate process, same as any other
node):

```
$ ros2 run aibo2_driver sample_recognition_view.py --no-display &   # publishes /recognition_view/image
$ rqt --perspective-file $(ros2 pkg prefix aibo2_driver)/share/aibo2_driver/resource/aibo2_dashboard.perspective
```

To instead use the short `rqt -p aibo2_dashboard` form, import the file once
(`rqt` > `Perspectives > Import...` > pick the file above) -- after that it's
remembered by name in rqt's own config (`~/.config/ros.org/rqt_gui.ini`), same
as the `Default` perspective.

If you rearrange the docks and want to keep it, `Perspectives > Export...`
over the same file (or `Perspectives > Create Perspective...` for a new one).

### Buttons: is there an existing plugin for this?

Two existing ones came up while building this, worth knowing about:

- **`rqt_publisher`** (`Plugins > Topics > Message Publisher`, available in
  this ROS2/Jazzy install already) -- publishes *any* topic/type with
  editable fields in a tree view, right-click a row for "Publish Selected
  Once" (a real one-shot, not just a repeating-rate checkbox). Good for
  ad-hoc/exploratory calls (e.g. an arbitrary `/look_at_point`) without
  touching code. Stock `rqt_publisher` *does* implement both `save_settings`
  and `restore_settings` (saves every configured row's topic/type/rate/
  expressions, `enabled` forced back to `False` on save) -- no custom
  subclass needed, confirmed with a clean round-trip test (fresh
  `--clear-config` session, one row configured, `Perspectives > Export`,
  fresh reload from that file, row and its exact expression value both come
  back). It also supports multiple instances of itself in one perspective
  (confirmed the same way `rqt_image_view`'s own `__1`/`__2`/... numbering
  already demonstrated) -- `aibo2_dashboard.perspective` ships with
  **four** separate `rqt_publisher` instances, one per category (Posture/
  Locomotion/Interaction/Audio, see the Dashboard section above for exactly
  which rows are in each and why), each with its own `dock_widget_title`
  set via the same generic per-dock-widget rename rqt_gui itself supports
  (right-click a dock's title bar), rather than one long scrollable list.
  All rows ship `enabled: False` on load -- loading a perspective is not a
  deliberate "start publishing this again" action, and silently resuming a
  continuous publish on an unattended restart would move the robot with
  nobody watching -- check the box or right-click "Publish Selected Once"
  to actually fire a row.
  The `/system/audio_ctrl/play` rows also carry a `request_id`
  expression (`'rqt_bark_%d' % i`, etc., using `rqt_publisher`'s own
  per-row publish counter `i`) -- without it the field is left at its
  type default (`''`), and aibo-sdk's `audio_manager` rejects every single
  publish with `ERROR_INVALID_REQUEST` (empty `request_id`), silently and
  with no sound, whether fired once or left running continuously. Found
  this by echoing `/system/audio_manager/status` while pressing Bark and
  seeing the rejection; confirmed the counter-based fix end-to-end (two
  "Publish Selected Once" clicks captured as `request_id='rqt_bark_1'`
  then `'rqt_bark_2'` on the real topic).
  There are also 13 more rows for every other category
  `docs/api/content-values/sound-categories.md` lists (sound effects:
  `breath`/`cheer`/`drinkWater`/`eatCookie`/`eatDryFood`/`eatNoodle`/
  `eatPear`/`eatWetFood`/`epiphany`/`marking`/`sniff`; music:
  `happyBirthday`), plus two speculative ones (`barkHappy`, `growl`) --
  `api.md`'s own field description for `PlayRequest.category` gives these
  as *examples* of an emotion-suffixed naming convention ("e.g. `bark`,
  `growl`, `barkHappy`"), but neither is in the categories table, so
  whether they're actually registered on this SDK version wasn't
  documented anywhere. Checked both for real, same way as the
  `request_id` bug above (publish + watch `/system/audio_manager/status`):
  `growl` plays for real (`STATUS_STARTED` then `STATUS_STOPPED`,
  `error_code: 0`) -- so the categories table in the docs is incomplete,
  at least for this robot/runtime version. `barkHappy` is genuinely
  unregistered (`STATUS_ERROR`, `ERROR_SOUND_NOT_FOUND`, exactly as its
  row's `rqt_test_barkHappy_%d` naming warns).
  The Posture instance's rows (`/posture_target`, routed through the new
  `posture_bridge.py` above since posture change is an action, not a plain
  topic `rqt_publisher` could hit directly) and the Locomotion instance's
  rows (`/control/motion_integrator/move_go_straight`/`move_turn_gravity`/
  `stop`, the same direct low-level topics `cmd_vel_bridge.py` uses,
  bypassing safety monitoring the same way -- fine for a
  manually-supervised one-shot button, see `cmd_vel_bridge.py`'s own
  docstring) both leave `stamp` at its type default (confirmed by
  `api.md`: "stamp is not used; the command is executed immediately after
  reception"), and the `stop` rows need no expressions at all for the
  normal-stop case since every `stop_*` field already defaults to `true`
  in `Stop.msg` itself (the emergency-stop row sets only `mode: 1`).
  Confirmed construction-time only so far (`PostureBridge` and all 12
  other nodes constructing together cleanly, `posture_bridge.py`'s own
  posture/feature-name routing logic exercised standalone) -- no action
  server / real robot available for that part of the testing done here,
  not yet exercised against the real robot.
- **`jsk_rqt_plugins`**'s `ServiceButtons`/`ServiceTabbedButtons`/`YesNoButton`
  -- JSK's own "labeled button -> fixed service/topic call" widgets, exactly
  the shape asked for (and there are existing `*.perspective` files for them
  in `~/.config` from other workspaces, e.g. `rqt_service_buttons`). **Only
  installed for ROS1 here** (`ros-one-jsk-rqt-plugins`) -- not yet ported to
  ROS2 Jazzy in this workspace, so not usable as-is for this dashboard. Say
  the word if porting that package (or just the button widgets) is wanted;
  until then, `rqt_publisher`'s rows above cover the same need directly.

`speech_to_text` and the recognition topics are viewed with generic
plugins too, no custom widget needed:
- **`rqt_topic`** (Topics > Topic Monitor) -- lists every topic with Hz, and
  expands one to show its live message content (like a GUI `ros2 topic echo`).
  Stock `rqt_topic` only saves/restores the tree column widths -- which
  topics are checked (monitored) is lost on every reload (`# TODO(Enhancement)
  Save/Restore tree expansion state` in its own source). Since this one's a
  real gap (unlike `rqt_publisher` above), it's patched rather than worked
  around: `../../../rqt_topic` in this workspace vendors
  `ros-visualization/rqt_topic` at `1.7.5` (matching the installed
  `ros-jazzy-rqt-topic`) with `save_settings`/`restore_settings` extended to
  also persist the set of checked top-level topic names, restoring them (and
  re-starting monitoring) as soon as each topic is next discovered --
  checking a topic that isn't publishing yet at rqt startup still gets
  checked automatically the moment it appears, confirmed with the same
  clean-reload test methodology as `rqt_publisher`. This overlays the stock
  `ros-jazzy-rqt-topic` package when the workspace is sourced; no new file
  was added under `aibo2_driver`'s own source for this.
- **`rqt_py_common`** -- a second, independent bug surfaced while testing the
  above against real topics: any action's implicit topics (e.g.
  `.../_action/feedback`) use a type string namespaced under `action`
  (`<pkg>/action/<Action>_FeedbackMessage`), but `get_message_class()` in
  stock `rqt_py_common` (used by both `rqt_topic` and `rqt_plot`) always
  checks that namespace against `"msg"`, logs `Malformed msg message_type`
  and returns `None` -- silently leaving those topics un-subscribable (no Hz,
  no content, checking them does nothing). Upstream tracks this as
  [ros-visualization/rqt#288](https://github.com/ros-visualization/rqt/issues/288)
  (open since 2023, no PR), confirmed via GitHub code/PR search before
  patching -- no existing fix to just apply. `../../../rqt/rqt_py_common` in
  this workspace vendors `ros-visualization/rqt` (monorepo) at `1.6.4`
  (matching installed `ros-jazzy-rqt-py-common`), sparse-checked-out to just
  the `rqt_py_common` subdir, with `get_message_class()` routing 3-part
  `action`-namespaced type strings to `rosidl_runtime_py.utilities.get_message()`
  instead -- which already knows these classes live nested as
  `<Action>.Impl.<Name>`, not re-exported flat the way plain messages are.
  Verified against a real `example_interfaces/Fibonacci` action server/client:
  `/fibonacci/_action/feedback` now resolves its message class, subscribes,
  and Topic Monitor shows live `goal_id`/`feedback` field content with zero
  errors logged, where before the checkbox silently did nothing.
- **`rqt_msg`** (Topics > Messages) -- pick one topic, see its latest message
  as a tree, continuously updated. Its own save/restore are no-op stubs
  (commented out in its source) -- left as-is since nothing here currently
  needs a pinned single-topic view that `rqt_topic`'s checkbox doesn't
  already cover.
Both work on raw fields (e.g. a touch gesture's `gesture_id` shows as a bare
number, not "pet_short") and one topic at a time, rather than a combined
timeline across touch + cuddle + speech -- an earlier `AiboDashboard` plugin
translated and combined these, but it was removed (see above) since nothing
here currently needs that enough to justify a custom widget over
`rqt_topic`/`rqt_msg`.

### Diagnostics -> rqt_robot_monitor

`diagnostics_bridge.py` (bridges table above) merges aibo-sdk's own, already-
standard `diagnostic_msgs` topics onto the conventional `/diagnostics` --
discovered while answering this, aibo-sdk needed no new message conversion
here, just one topic for tools to look at instead of four.

That alone is enough for **`rqt_runtime_monitor`** (`Plugins > Robot Tools >
Runtime Monitor`) -- confirmed working live, no extra setup, no package
installs. (One real finding from checking this: `/behavior/approach_object/status`
and `/behavior/move_controller/status` both come from aibo-sdk with the
identical literal name `"move_controller status"`, and `approach_object`'s
copy reported `level: ERROR` even while its own `values` said `status: active`
-- possibly an aibo-sdk-side labeling bug, not something introduced here.
`diagnostics_bridge.py` prefixes each with its action name so they're at
least distinguishable in the merged feed.)

**`rqt_robot_monitor`** is pickier: it hardcodes the topic `/diagnostics_agg`,
which only `diagnostic_aggregator` (consuming our `/diagnostics` and
regrouping it per `config/diagnostic_analyzers.yaml`) produces -- plain
`/diagnostics` isn't enough for this one plugin specifically.
`aibo2_driver.launch.py` now launches it too (third `Node` entry,
`diagnostic_aggregator`/`aggregator_node`, same params file), but the
package itself needs installing once first (not `rosdep`-resolvable
without sudo, so not done automatically by this package's build):

```
$ sudo apt install ros-jazzy-diagnostic-aggregator
```

`diagnostic_analyzers.yaml` groups things into Behavior/Sensors/Sensor Bridge
-- written from the documented config format but **not yet run live** (needs
the apt install above first); worth a sanity check once that's in place.
