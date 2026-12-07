--[[
Publishes every car in the session to the shared memory file `Local\AARK_cars` once per graphics frame, for
ac-state to copy alongside the game's own shared memory. The layout is defined in ac-state at
`acs/shared_memory/ac/cars.py`; keep the two in step.

Each record holds the car's index, its `bodyTransform` (the transform applied to its 3D model) as 16 floats in
row order, its car ID and the file name of its main model from LOD_0 in the car's lods.ini. Names are written
once per car, as they do not change within a session.
]]
local ffi = require('ffi')

local VERSION = 1
local MAX_CARS = 64
local NAME_BYTES = 64

local table = ac.writeMemoryMappedFile('AARK_cars', [[
  int32_t version;
  int32_t frame;
  int32_t count;
  int32_t padding;
  struct {
    int32_t index;
    float transform[16];
    char id[64];
    char model[64];
  } cars[64];
]])

local namesWritten = {}

local function writeName(field, text)
  local length = math.min(#text, NAME_BYTES - 1)
  ffi.fill(field, NAME_BYTES, 0)
  ffi.copy(field, text, length)
end

local function modelFile(index)
  local lods = ac.INIConfig.carData(index, 'lods.ini')
  return lods and lods:get('LOD_0', 'FILE', '') or ''
end

local function writeTransform(field, m)
  local rows = { m.row1, m.row2, m.row3, m.row4 }
  for r = 1, 4 do
    local row = rows[r]
    local base = (r - 1) * 4
    field[base] = row.x
    field[base + 1] = row.y
    field[base + 2] = row.z
    field[base + 3] = row.w
  end
end

function script.update(dt)
  local sim = ac.getSim()
  local count = math.min(sim.carsCount, MAX_CARS)
  for i = 0, count - 1 do
    local car = ac.getCar(i)
    local record = table.cars[i]
    record.index = i
    if car then
      writeTransform(record.transform, car.bodyTransform)
    end
    if not namesWritten[i] then
      writeName(record.id, ac.getCarID(i) or '')
      writeName(record.model, modelFile(i))
      namesWritten[i] = true
    end
  end
  table.frame = sim.frame
  table.count = count
  table.version = VERSION
end
