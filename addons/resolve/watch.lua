-- DaVinci Resolve의 지금 페이지와 렌더링 진행을 읽어 한 줄에 하나씩 알린다. Resolve를 바꾸는 말은 하지 않는다.
-- Resolve에 딸린 fuscript로 돌린다: fuscript -q -l lua watch.lua
--
--   app 21.2.2.9              이어졌다
--   page color                페이지가 바뀌었다. 열린 프로젝트가 없거나 프로젝트 관리자가 떠 있으면 -
--   job <번호> running 42     렌더링. 끝나면 done, cancelled, failed와 걸린 시간(ms)
--   beat                      1초마다. 듣는 프로그램이 꺼졌으면 여기서 알고 끝난다
--
-- 끝나는 값: 0 듣는 쪽이 꺼졌다, 2 Resolve가 없거나 바깥 스크립트를 받지 않는다, 3 Resolve가 꺼졌다
local PAGE, SLOW = 0.2, 1.0         -- 페이지와 렌더링을 살피는 간격(초)

local app = bmd.scriptapp("Resolve")
if not app then os.exit(2) end

local function say(...)
  if not io.write(table.concat({ ... }, " "), "\n") or not io.flush() then os.exit(0) end
end
local function word(value) return (tostring(value):gsub("[^%w._-]", "_")) end

local STATES = {
  ["Rendering"] = "running", ["Complete"] = "done", ["Failed"] = "failed",
  ["Cancelled"] = "cancelled", ["Background Render Cancelled"] = "cancelled", ["Remote Render Cancelled"] = "cancelled",
}
local version = app:GetVersionString()
if not version then os.exit(3) end
say("app", word(version))

local page, jobs, slow = nil, {}, 0
local function open()
  local manager = app:GetProjectManager()
  return manager and manager:GetCurrentProject()
end
-- 지금 하는 렌더링과, 하는 것을 본 뒤에 끝난 렌더링을 알린다. 전에 끝난 것은 세지 않는다.
local function render()
  local project = open()
  if not project or not project:IsRenderingInProgress() and next(jobs) == nil then return end
  for _, job in ipairs(project:GetRenderJobList() or {}) do
    local id = job.JobId
    local s = id and project:GetRenderJobStatus(id) or {}
    local state = STATES[s.JobStatus]
    if state == "running" or state and jobs[id] then
      local line = table.concat({ word(id), state, math.floor(s.CompletionPercentage or 0), state == "done" and s.TimeTakenToRenderInMs or nil }, " ")
      if jobs[id] ~= line then say("job", line) end
      jobs[id] = state == "running" and line or nil
    end
  end
end

while true do
  if not app:GetVersionString() then os.exit(3) end
  local now = app:GetCurrentPage()
  if not now then
    -- 렌더링하는 동안에는 페이지를 알려 주지 않는다. 그 전의 페이지에 그대로 있다. 이어졌을 때 이미 하고 있었으면 어느 페이지인지 모른다.
    local project = open()
    now = project and project:IsRenderingInProgress() and (page ~= "-" and page or "render") or "-"
  end
  if now ~= page then page = now; say("page", word(page)) end
  local t = bmd.gettime()
  if t - slow >= SLOW then slow = t; render(); say("beat") end
  bmd.wait(PAGE)
end
