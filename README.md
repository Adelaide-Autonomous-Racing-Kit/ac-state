# Assetto Corsa State
Module that scrapes Assetto Corsa's memmory and forwards it via a socket server.

See the [Assetto Corsa Interface installation instructions](https://github.com/Adelaide-Autonomous-Racing-Kit/ac-interface?tab=readme-ov-file#installation) on how to use it with ACI. 

See our [releases](https://github.com/Adelaide-Autonomous-Racing-Kit/ac-state/releases) for the latest binary.

## Other cars
Assetto Corsa's shared memory only describes the player's car. With [Custom Shaders Patch](https://acstuff.club/patch/) installed, the AARKCars Lua app in `lua/AARKCars` publishes every car in the session (pose, car ID and model file) once per frame, and the state server sends it with each state under `cars`.
To install it copy `lua/AARKCars` into `apps/lua/` in the Assetto Corsa install folder; it runs without being opened, as its manifest sets `LAZY = NONE`.
The table's layout is in `src/acs/shared_memory/ac/cars.py`, which must be kept in step with the app.
Without Custom Shaders Patch the app does not run and `cars` is empty.
