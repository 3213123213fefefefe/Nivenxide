"""Regression checks for the attached Blade route; behavioral tests run real Luau functions.
Run with LUAU_BIN=/path/to/luau python -m unittest discover -s blade23/tests.
"""
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
VEC = r'''
local Vec={}
Vec.__index=function(self,key)
 if key=="Magnitude" then return math.sqrt(self.X*self.X+self.Y*self.Y+self.Z*self.Z) end
 if key=="Unit" then return self/self.Magnitude end
 return Vec[key]
end
local Vector3={new=function(x,y,z) return setmetatable({X=x,Y=y,Z=z},Vec) end}
Vec.__add=function(a,b) return Vector3.new(a.X+b.X,a.Y+b.Y,a.Z+b.Z) end
Vec.__sub=function(a,b) return Vector3.new(a.X-b.X,a.Y-b.Y,a.Z-b.Z) end
Vec.__mul=function(a,b) return Vector3.new(a.X*b,a.Y*b,a.Z*b) end
Vec.__div=function(a,b) return Vector3.new(a.X/b,a.Y/b,a.Z/b) end
function Vec:Dot(b) return self.X*b.X+self.Y*b.Y+self.Z*b.Z end
'''

class RouteTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = (ROOT / 'sentinel.lua').read_text()
        cls.luau = os.environ.get('LUAU_BIN') or shutil.which('luau')

    def part(self, start, end):
        a = self.source.index(start)
        return self.source[a:self.source.index(end, a)]

    def run_luau(self, body):
        if not self.luau:
            self.skipTest('Set LUAU_BIN to run behavioral Luau checks')
        with tempfile.TemporaryDirectory() as folder:
            script = Path(folder) / 'check.luau'
            script.write_text(body)
            result = subprocess.run([self.luau, str(script)], capture_output=True, text=True, timeout=25)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_verified_config_writes_recover_partial_files_and_delete_backups(self):
        io=self.part('    function SaveManager:ReadConfig(', '    function SaveManager:Save(name)')
        delete=self.part('    function SaveManager:Delete(name)', '    function SaveManager:RefreshConfigList()')
        self.run_luau(r'''
local disk={};local failedPath;local silent=false
local payloads={old={version=1,objects={{idx="RotAlts",value={Offline=true}}}},new={version=1,objects={{idx="RotAlts",value={NewAlt=true}}}}}
local HttpService={JSONDecode=function(_,value) assert(payloads[value],"invalid JSON");return payloads[value] end}
local isfile=function(path) return disk[path]~=nil end
local readfile=function(path) return disk[path] end
local writefile=function(path,value)
 if path==failedPath then
  if silent then disk[path]="truncated";return end
  error("disk error")
 end
 disk[path]=value
end
local delfile=function(path) disk[path]=nil end
local SaveManager={Folder="sentinel",CheckSubFolder=function() return false end}
'''+io+delete+r'''
local file="sentinel/configs/Bots.json"
assert(SaveManager:WriteConfig(file,"old") and disk[file]=="old" and not disk[file..".pending"])
failedPath=file;silent=true
local ok,why=SaveManager:WriteConfig(file,"new")
assert(not ok and why:find("verificar",1,true),"a silent short write must not report success")
assert(disk[file..".bak"]=="old" and disk[file..".pending"]=="new")
local data,path=SaveManager:ReadConfig(file,1)
assert(data==payloads.new and path==file..".pending","recover the completed pending copy after an interrupted primary write")
disk[file..".pending"]="invalid"
data,path=SaveManager:ReadConfig(file,1);assert(data==payloads.old and path==file..".bak")
failedPath=nil;assert(SaveManager:WriteConfig(file,"new"))
assert(disk[file..".bak"]=="old","an invalid primary must not replace the last valid backup")
assert(SaveManager:ReadConfig(file,1)==payloads.new)
failedPath=file..".pending";silent=false
assert(not SaveManager:WriteConfig(file,"old") and disk[file]=="new","a staging failure preserves the committed config")
assert(SaveManager:Delete("Bots"));assert(not SaveManager:ReadConfig(file),"Delete must not resurrect a backup")
''')

    def test_profile_load_awaits_yielding_setters_and_aborts_on_unload(self):
        load=self.part('    function SaveManager:Load(name)', '    function SaveManager:Delete(name)')
        self.run_luau(r'''
local completed={};local returned=false;local task={wait=function() coroutine.yield() end}
local SaveManager={Folder="sentinel",Ignore={},Library={},Parser={},CheckFolderTree=function() end,CheckSubFolder=function() return false end}
SaveManager.ReadConfig=function() return {objects={{idx="BladeFarm",type="Input"},{idx="RotAlts",type="Input"}}} end
SaveManager.Parser.Input={Load=function(idx)
 coroutine.yield();table.insert(completed,idx)
end}
'''+load+r'''
local co=coroutine.create(function() assert(SaveManager:Load("Bots"));returned=true end)
assert(coroutine.resume(co) and not returned and #completed==0)
assert(coroutine.resume(co) and not returned and completed[1]=="BladeFarm")
assert(coroutine.resume(co) and returned and completed[2]=="RotAlts")
completed={};returned=false
co=coroutine.create(function() assert(not SaveManager:Load("Bots"));returned=true end)
assert(coroutine.resume(co));SaveManager.Library.Unloaded=true
assert(coroutine.resume(co) and returned and #completed==1,"never apply further controls after Unload")
''')

    def test_preference_flush_waits_for_inflight_write_then_saves_latest_controls(self):
        save=self.part('        bladePrefs.save=function()', '        bladePrefs.restore=function()')
        self.run_luau(r'''
local version="old";local disk;local count=0;local paused=true
local bladePrefs={ready=true,file="settings",snapshot=function() return version end}
local a11542={State={}};local writefile=function() end;local warn=function() end
local game={GetService=function() return {JSONEncode=function(_,v) return v end} end}
local SaveManager={WriteConfig=function(_,_,text)
 count+=1;if paused then coroutine.yield() end;disk=text;return true
end}
local task={wait=function() coroutine.yield() end}
'''+save+r'''
local writer=coroutine.create(bladePrefs.save);assert(coroutine.resume(writer) and bladePrefs.saving)
version="new";local flushed=false
local close=coroutine.create(function() assert(bladePrefs.flush());flushed=true end)
assert(coroutine.resume(close) and not flushed and count==1)
paused=false;assert(coroutine.resume(writer) and disk=="old")
assert(coroutine.resume(close) and flushed and disk=="new" and bladePrefs.last=="new" and count==2)
''')

    def test_profile_wrapper_always_releases_loading_guard_and_flushes_manual_load(self):
        wrapper=self.part('        local Load = SaveManager.Load', '        a11542.Maid:Give(function()\n          qResult11.remove("loaded_config")')
        self.run_luau(r'''
local a11542={State={}};local fail=false;local pause=true;local flushes=0
local SaveManager={Load=function()
 if pause then coroutine.yield() end
 if fail then error("unreadable profile") end
 return true
end}
local Library23={Toggles={BlatantMode={Value=true},RiskyMode={Value=false},PersistentConfigs={Value=true}}}
local fn1401=function() end;local Callback14=function() end;local qResult11={set=function() end}
local bladePrefs={ready=true,flush=function() flushes+=1;return true end}
'''+wrapper+r'''
local done=false
local co=coroutine.create(function() assert(SaveManager:Load("Bots"));done=true end)
assert(coroutine.resume(co) and a11542.State.loadingConfig and not done and flushes==0)
assert(not SaveManager:Load("Other"),"do not interleave two config loads")
assert(coroutine.resume(co) and done and not a11542.State.loadingConfig and flushes==1)
pause=false;fail=true
local ok,why=SaveManager:Load("Broken")
assert(not ok and why:find("unreadable",1,true) and not a11542.State.loadingConfig and flushes==1)
fail=false;assert(SaveManager:Load("Bots") and flushes==2,"a failed load cannot permanently block saving")
''')

    def test_unload_continues_after_cleanup_errors_and_preserves_new_library_owner(self):
        unload=self.part('function Library:Unload()', 'Library:GiveSignal(UserInputService.WindowFocused:')
        self.run_luau(r'''
local warnings=0;local warn=function() warnings+=1 end
local env={};local getgenv=function() return env end;local other={};env.Library=other
local Library={Signals={},UnloadSignals={}};local after=false;local stopped=false;local destroyed=0;local detached=0
for _,k in {"Toggles","Options","Registry","Tabs","KeybindRows","SearchIndex","SearchBoxes"} do Library[k]={test=true} end
local DimState={};local ScreenGui={Destroy=function() destroyed+=1 end}
local Cursor={Remove=function() error("broken Drawing") end};local CursorOutline={Remove=function() detached+=1 end}
local RunService={UnbindFromRenderStep=function() end};local UserInputService={};local OriginalMouseIconEnabled=true
Library.BeforeUnload=function() stopped=true;error("one stop callback failed") end
Library.UnloadSignals={function() assert(stopped);error("failed cleanup") end,function() detached+=1;Library:Unload() end}
Library.Signals={{Disconnect=function() detached+=1 end},{Disconnect=function() error("bad connection") end}}
Library.AfterUnload=function() after=true end
'''+unload+r'''
Library:Unload();Library:Unload()
assert(after and Library.UnloadFinished and Library.Unloaded and not Library.Unloading)
assert(destroyed==1 and detached==3 and warnings==4 and next(Library.Options)==nil)
assert(env.Library==other,"a late cleanup must not erase a newer library")
''')

    def test_maid_cleans_remaining_resources_after_error_without_cancelling_itself(self):
        maid=self.part('    local fn42 = function()', '    tbl44.d = function()')
        self.run_luau(r'''
local warnings=0;local warn=function() warnings+=1 end
local cancelled={};local task={cancel=function(thread) table.insert(cancelled,thread) end,defer=function() error("must not cancel the cleanup thread") end}
'''+maid+r'''
local cleaned=0;local m=fn42().new()
local other=coroutine.create(function() end)
m:Give(function() error("failed one resource") end)
m:Give(coroutine.running());m:Give(other)
m:Give(function() cleaned+=1 end)
m:DoCleaning();m:DoCleaning()
assert(cleaned==1 and warnings==1 and #cancelled==1 and cancelled[1]==other and next(m._tasks)==nil)
''')

    def test_loader_recovers_stale_flags_missing_ui_and_new_datamodel_for_same_job(self):
        loader=(ROOT/'loader.lua').read_text()
        self.run_luau(r'''
local env={};local getgenv=function() return env end;local warn=function() end
local clock=100;local os={clock=function() return clock end,time=function() return 1 end}
local game={JobId="same",PlaceId=1,IsLoaded=function() return true end,HttpGet=function() return "runtime" end}
local starts=0;local cleaned=0
local loadstring=function() return function()
 starts+=1
 local session=env.__BLADE23_SESSION
 session.runtimeHandoff=nil;session.state="running";session.library={ScreenGui={Parent=true}}
 return true
end end
local function execute()
'''+loader+r'''
end
env.__BLADE23_SESSION={state="failed",executing=true,jobId="same",started=100}
assert(execute() and starts==1,"failed executing flags must not block recovery")
assert(not execute() and starts==1,"a healthy UI must remain protected from a duplicate instance")
local old=env.__BLADE23_SESSION
old.library.ScreenGui.Parent=nil;old.cleanup=function() cleaned+=1 end
assert(execute() and starts==2 and cleaned==1,"missing UI requires reclaiming the old runtime")
env.__BLADE23_SESSION={state="loading",jobId="same",started=0,updated=0}
assert(execute() and starts==3,"a stalled load must release its lock")
old=env.__BLADE23_SESSION;old.gameRef={};old.cleanup=function() error("do not restore hooks from another DataModel") end
assert(execute() and starts==4,"rejoin to the same JobId can still be a new DataModel")
''')

    def test_startup_watchdog_cancels_abandoned_loader_and_allows_retry(self):
        helper=(ROOT/'loader.lua').read_text().split('local session=__bladeSession(false)')[0]
        self.run_luau(r'''
local env={};local getgenv=function() return env end;local game={JobId="same",PlaceId=1}
local clock=0;local os={clock=function() return clock end};local jobs={};local cancelled={};local notices=0;local warn=function() notices+=1 end
local task={wait=function() coroutine.yield() end,cancel=function(thread) cancelled[thread]=true end}
task.spawn=function(fn) local co=coroutine.create(fn);table.insert(jobs,co);assert(coroutine.resume(co));return co end
'''+helper+r'''
local first=__bladeSession(false);local cleaned=0
first.guardKey="legacy";env.legacy=first;first.cleanup=function() cleaned+=1 end
clock=91;assert(coroutine.resume(jobs[1]))
assert(first.cancelled and first.state=="failed" and cleaned==1 and env.legacy==nil and notices==1)
local second=__bladeSession(false)
assert(second~=first and env.__BLADE23_SESSION==second and second.state=="loading")
second.runtimeHandoff=true;assert(__bladeSession(true)==second and not second.runtimeHandoff)
assert(__bladeSession(true)==nil,"only the authorized runtime may consume the loader handoff")
env.__BLADE23_SESSION={state="loading",phase="execute",jobId="same",started=clock,report={test=true}}
local legacy=env.__BLADE23_SESSION
assert(__bladeSession(true)==legacy and legacy.abort and legacy.report.test and legacy.executing,"cached loaders must be upgraded in place")
''')

    def test_unload_flushes_settings_before_stopping_bots(self):
        before=self.part('      res653.BeforeUnload=function()', '      local v3327 =')
        self.run_luau(r'''
local __bootSession={};local res653={};local value="selected";local saved;local observed=false
local tbl743={State={bots={{stop=function() value="cleared" end}},flushBladeSettings=function() saved=value;return true end}}
local task={wait=function() observed=true end};local warn=function() error("no errors expected") end
'''+before+r'''
res653.BeforeUnload()
assert(saved=="selected" and value=="cleared" and observed and tbl743.State.unloading)
assert(__bootSession.state=="unloading" and __bootSession.unloadThread==coroutine.running())
''')

    def test_teleport_resume_flushes_even_when_already_queued_and_blocks_unsaved_hop(self):
        queue=self.part('      tbl208.queueResume = function(force)', '      local setupResume = function()')
        self.run_luau(r'''
local game={JobId="same"};local flushes=0;local queued=0;local success=true
local tbl208={beforeResume=function() flushes+=1;return success,"disk full" end,resumeQueueFunction=function() return function() queued+=1 end end}
local fn406=function() return "loader" end
'''+queue+r'''
assert(tbl208.queueResume() and flushes==1 and queued==1)
assert(tbl208.queueResume() and flushes==2 and queued==1)
success=false;local ok,why=tbl208.queueResume(true)
assert(not ok and queued==1 and why:find("disk full",1,true))
''')

    def test_rot_resume_waits_for_full_configuration_and_cancels_on_unload(self):
        start=self.source.index('        task.spawn(function()\n          if qResult4.get("rotbot_active")')
        code=self.source[start:self.source.index('\n      end\n    end\n    tbl44.N',start)]
        self.run_luau(r'''
local readyAt=30;local clock=0;local starts=0;local stoppedAt;local callback
local task={spawn=function(fn) callback=fn end,wait=function(dt)
 clock+=dt
 if clock>=readyAt then a1849.State.notificationsReady=true end
 if stoppedAt and clock>=stoppedAt then Library9.Unloaded=true end
end}
local qResult4={get=function(k) if k=="rotbot_active" then return "true" end end,remove=function() end}
local DResult3={claimResume=function() return true end};local Options9={}
local rotSupplier={}
a1849={State={}}
Library9={Toggles={RotSupplierResume={Value=true},RotBotEnabled={SetValue=function(_,v) assert(v and clock>=readyAt+2);starts+=1 end}}}
'''+code+r'''
callback();assert(starts==1 and clock>=32,"15 seconds is not a safe deadline for configs on a loaded PC")
clock=0;starts=0;readyAt=30;stoppedAt=1;a1849.State.notificationsReady=false
callback();assert(starts==0 and clock<2,"Unload must cancel a pending automatic restart")
''')

    def test_diagnostic_samples_cannot_keep_stalled_startup_alive(self):
        startup=self.source[:self.source.index('local __UI_FILES =')]
        self.run_luau(r'''
local env={};local getgenv=function() return env end;local game={JobId="job",PlaceId=1}
local clock=0;local os={clock=function() return clock end}
'''+startup+r'''
assert(__bootSession.updated==0)
clock=89;__bootMark("sample",true)
assert(__bootSession.updated==0,"background memory samples are not startup progress")
__bootMark("next-module");assert(__bootSession.updated==89)
__bootSession.cancelled=true
assert(pcall(__bootMark,"sample",true),"late diagnostics must be silent after Unload")
assert(not pcall(__bootMark,"ready"),"an unloaded initializer must not become running later")
''')

    def test_runtime_and_loader_share_the_session_gate_and_no_backpack_boot_deadlock(self):
        loader=(ROOT/'loader.lua').read_text().split('local session=__bladeSession(false)')[0]
        runtime=self.source.split('local __bootSession=__bladeSession(true)')[0]
        self.assertEqual(loader,runtime)
        startup=self.part('    local Players = aResult.Players\n    if not ({', '    local flag11 = false')
        self.assertNotIn('WaitForChild("Backpack")',startup)
        self.assertNotIn('type(getgenv()[res42])',startup)
        self.assertIn('getgenv()[res42]=__bootSession',startup)

    def test_exact_attached_points_and_gui(self):
        expected = json.loads((ROOT / 'routes' / 'Blade.json').read_text())['points']
        route = self.part('__L3.bladeRoute={', 'a1723.State.bladeRoutePoints=')
        positions = re.findall(r'Vector3.new\(([^)]+)\)', route)
        self.assertEqual(len(positions), 14)
        for actual, point in zip(positions, expected):
            self.assertEqual(tuple(map(float, actual.split(','))), tuple(point[k] for k in ('x','y','z')))
        self.assertIn('blade23Tabbox:AddTab("Filas")', self.source)
        self.assertIn('blade23Tabbox:AddTab("Rot")', self.source)
        self.assertNotIn('blade23Tabbox:AddTab("Cela XP")', self.source)
        self.assertIn('__L3.hiddenSetup:AddDropdown("ProgRoute"', self.source)
        self.assertIn('__L3.hiddenSetup:AddSlider("BladeDamageGoal"', self.source)
        self.assertIn('netUI.box:SetVisible(false)', self.source)
        self.assertIn('tbl358.localOnly=true', self.source)
        self.assertIn('__L3.bladePrepareLegacy=function()', self.source)
        self.assertIn('__L3.bladeXPShriekersLegacy=function()', self.source)

    def test_supply_and_xp_fifo(self):
        supply = self.part('__L3.bladeSupplyAssignments=function', '__L3.bladePrepare=function')
        xp = self.part('__L3.bladeAssignments=function', '__L3.bladeWorkerPath=')
        self.run_luau('local __L3={}\n'+supply+xp+r'''
local roster={{userId=2,name="B",stage="B1_PREP",supplyJoined=2},{userId=1,name="A",stage="B1_PREP",supplyJoined=1}}
assert(__L3.bladeSupplyAssignments(roster).userId==1)
roster[1].supplyState="running";assert(__L3.bladeSupplyAssignments(roster).userId==2)
roster[1].stage="B1_SWORD";assert(__L3.bladeSupplyAssignments(roster).userId==2,"hold while leaving P4")
roster[1].supplyState=nil;assert(__L3.bladeSupplyAssignments(roster).userId==1)
local r={{userId=1,joined=1,stage="B1_XP",preference="Automatic",shrAvailable=true},
 {userId=2,joined=2,stage="B1_XP",preference="Automatic",shrAvailable=true},
 {userId=3,joined=3,stage="B1_XP",preference="Shriekers",shrAvailable=true}}
local a=__L3.bladeAssignments(r);assert(a[1]=="shriekers" and a[2]=="scrooms" and not a[3])
r[1].farmState="running";r[1].slot="shriekers";r[1].stage="B1_EXIT"
for _,e in r do e.shrAvailable=false end
a=__L3.bladeAssignments(r);assert(a[1]=="shriekers" and a[2]=="scrooms" and not a[3])
''')

    def test_collection_path_and_requirements(self):
        prepare=self.part('__L3.bladePrepare=function()', '__L3.bladeBuySword=function()')
        requirements=self.part('__L3.bladeSupplyRequirements=function()', '__L3.bladeCollect=function()')
        self.run_luau(r'''
local __L3={bladeWorker={},bladeRoute={[4]={}}}
local near=function() return true end
local tbl303={true};local tbl308={{}}
local LocalPlayer21={UserId=1,Character={}}
local DateTime={now=function() return {UnixTimestampMillis=1} end}
local task={wait=function() end}
local method="Rots";local silver=0;local owner=2;local inventory={};local moves={};local bags={};local phase;local status
__L3.bladeValue=function(_,d) return method end
__L3.bladeSilverGoal=function() return method=="Rots" and 100 or 660 end
__L3.bladeWorkerTick=function() __L3.bladeSupplyOwner=owner end
__L3.bladeMovePoint=function(p) table.insert(moves,p);return true end
__L3.bladeBagPickup=function(v) table.insert(bags,v) end
__L3.bladeCollect=function() end
__L3.bladePointReached=function() return true end
__L3.bladeCount=function(n) return inventory[n] or 0 end
__L3.bladePhase=function(p) phase=p end
__L3.bladeStatus=function(t) status=t end
local getServerValue=function() return silver end
local fn542=function() end
'''+requirements+prepare+r'''
__L3.bladePrepare();assert(table.concat(moves,",")=="1,2,3" and not phase and bags[#bags]==false)
owner=1;__L3.bladePrepare();assert(moves[#moves]==4 and bags[#bags]==true and not phase)
silver=99;__L3.bladePrepare();assert(not phase)
silver=100;__L3.bladePrepare();assert(phase=="B1_SWORD" and moves[#moves]==5 and bags[#bags]==false)
method="Quests";tbl308[1]={};__L3.bladeAtSupplyWait=false;__L3.bladeWorker.supplyState=nil;phase=nil;silver=660
__L3.bladePrepare();assert(not phase and status:find("Tespian",1,true))
inventory={['Liquid Wisdom']=1,['Health Potion']=1,['Ice Protection']=1,['Tespian Elixir']=5}
__L3.bladePrepare();assert(phase=="B1_SWORD")
''')

    def test_shrieker_gate_healing_sword_then_fists(self):
        farm=self.part('__L3.bladeXPShriekers=function()', '__L3.bladeXP=function()')
        self.run_luau(r'''
local __L3={bladeFarmAssigned="shriekers",bladeFullHP=function(h) return h.Health>=h.MaxHealth end}
local tbl303={true};local tbl308={{}}
local clock=0;local healedAt
local os={clock=function() return clock end}
local LocalPlayer21={Character={FindFirstChildOfClass=function() return {UnequipTools=function() end} end}}
local a1723={State={mana={decharge=function() end}}}
local live={};local v966={FindFirstChild=function() return live end}
local listeners={};local hum={Health=192,MaxHealth=200}
local mob={hum=hum,model={Parent=live},root={Position={}}}
local function setHP(hp) hum.Health=hp;for _,entry in listeners do if entry.on then entry.fn(hp) end end end
hum.HealthChanged={Connect=function(_,fn) local e={on=true,fn=fn};table.insert(listeners,e);return {Disconnect=function() e.on=false end} end}
local entered=false;local combat=false
local task={wait=function(t)
 assert(not combat,"HP-full gate or stability wait must not run during attacks")
 clock+=t or 0.1
 if not healedAt and clock>=1 then healedAt=clock;setHP(200) end
end}
__L3.bladeValue=function(n,d) return n=="BladeShrCount" and 1 or d end
__L3.bladeCellLoad=function() return {} end
__L3.bladeCellBounds=function() return {},{} end
__L3.bladeShriekers=function() return {mob} end
__L3.bladeStanding=function() return clock>=7 end
__L3.bladeMovePoint=function(n)
 assert(n==9 and clock-healedAt>=3 and __L3.bladeStanding());entered=true;return true
end
__L3.bladeStatus=function() end
__L3.bladeInCell=function() return true end
__L3.bladeMobInCell=function() return true end
__L3.fn610=function() end
local fn580=function() assert(entered) end
local fn542=function() end
local swordCalls,fistCalls,unlockCalls=0,0,0
__L3.bladeAttack=function(done)
 combat=true;__L3.bladeCounting=true
 if __L3.bladeCombatMode=="sword" then
  swordCalls+=1
  for i=1,838 do setHP(200);setHP(192) end
  assert(tbl308[1].bladeDamage==6704 and (tbl308[1].bladeFistDamage or 0)==0)
 elseif __L3.bladeCombatMode=="unlock" then
  unlockCalls+=1
  for i=1,3 do
   __L3.bladeUnlockAwaiting=true;setHP(200);setHP(192);setHP(184)
   assert(tbl308[1].bladeUnlockHits==i,"multiple damaged mobs/deltas from one M1 must not count twice")
  end
  assert(tbl308[1].bladeFistDamage==0,"ordinary punches do not count toward charged damage")
 else
  fistCalls+=1;assert(tbl308[1].bladeDamage==6704)
  for i=1,75 do setHP(200);setHP(192) end
 end
 assert(done());combat=false
end
'''+farm+r'''
assert(__L3.bladeXPShriekers())
assert(swordCalls==1 and fistCalls==1 and unlockCalls==1 and tbl308[1].bladeUnlockHits==3 and tbl308[1].bladeDamage==6704 and tbl308[1].bladeFistDamage==600)
assert(not __L3.bladeCounting and not __L3.bladeCombatMode)
for _,e in listeners do assert(not e.on,"HP listener leak") end
-- Resumed sword-complete runs only need remaining fist XP, retaining the sword count.
setHP(200);tbl308[1]={bladeDamage=6704,bladeFistDamage=144};listeners={};swordCalls=0;fistCalls=0
__L3.bladeAttack=function(done)
 combat=true;assert(__L3.bladeCombatMode=="fist");__L3.bladeCounting=true;fistCalls+=1
 for i=1,57 do setHP(200);setHP(192) end
 assert(done());combat=false
end
assert(__L3.bladeXPShriekers());assert(tbl308[1].bladeFistDamage==600 and swordCalls==0 and fistCalls==1)
-- Interrupted unlock resumes from two confirmed ordinary hits instead of restarting from zero.
setHP(200);tbl308[1]={bladeDamage=6704,bladeFistDamage=0,bladeUnlockHits=2};listeners={}
local plainRemaining=0
__L3.bladeAttack=function(done)
 combat=true;__L3.bladeCounting=true
 if __L3.bladeCombatMode=="unlock" then
  plainRemaining+=1;__L3.bladeUnlockAwaiting=true;setHP(192)
  assert(tbl308[1].bladeUnlockHits==3)
 else
  assert(__L3.bladeCombatMode=="fist")
  for i=1,75 do setHP(200);setHP(192) end
 end
 assert(done());combat=false
end
assert(__L3.bladeXPShriekers() and plainRemaining==1)
''')

    def test_mana_punch_unequips_and_requires_charge(self):
        punch=self.part('__L3.bladeManaPunch=function', '__L3.bladeXPShriekers=function')
        self.run_luau(r'''
local __L3={bladeStatus=function() end}
local tool={};local mana={Value=10};local hum={UnequipTools=function() tool=nil end}
local character={FindFirstChildOfClass=function() return hum end,FindFirstChild=function(_,key) if key=="Mana" then return mana end end,FindFirstChildWhichIsA=function() return tool end}
local LocalPlayer21={Character=character};local charges,attacks=0,0
local tbl308={{bladeFistDamage=0}}
local fn576=function() return false end
local os={clock=function() return 0 end}
local task={wait=function() end}
local a1723={State={mana={chargeUntil=function(target,running) assert(target==95);charges+=1;mana.Value=95 end}}}
local fn577=function() assert(not tool);attacks+=1;mana.Value-=10 end
'''+punch+r'''
assert(__L3.bladeManaPunch(function() return true end));assert(charges==1 and attacks==4)
mana.Value=10;a1723.State.mana.chargeUntil=function() end
assert(not __L3.bladeManaPunch(function() return true end));assert(attacks==4)
''')

    def test_p10_danger_and_p14_turn_order(self):
        exit_xp=self.part('__L3.bladeExitXP=function()', '__L3.bladeUseTespian=function()')
        orderly=self.part('__L3.bladeOrderly=function()', '__L3.bladeQuestReady=function')
        self.run_luau(r'''
local __L3={bladeStatus=function() end}
local tbl303={true};local tbl308={{bladeXPMethod="shriekers"}}
local danger=true;local turn=false;local complete=false;local method="Rots";local phase;local moves={};local binds={}
local LocalPlayer21={Character={}}
local fn537=function() return danger end
local fn542=function() end
local fn580=function() end
local near=function() return true end
local task={wait=function() end}
__L3.bladeMovePoint=function(n) table.insert(moves,n);return true end
__L3.bladeRelease=function() end
__L3.bladeStanding=function() return true end
__L3.bladePhase=function(p) phase=p end
__L3.bladeValue=function() return method end
__L3.bladeUseTespian=function() return true end
__L3.setInn=function(name) table.insert(binds,name);return true end
__L3.bladeRoute={[14]={}}
__L3.bladePointReached=function() return true end
local joined=0
local a1723={State={joinRotReceiverQueue=function() joined+=1;return true end,
 rotReceiverQueueComplete=function() return complete end,rotReceiverHasTurn=function() return turn end}}
'''+exit_xp+orderly+r'''
__L3.bladeExitXP();assert(not phase and #moves==1 and moves[1]==10)
danger=false;__L3.bladeExitXP();assert(phase=="B2_ORDERLY" and #moves==1)
phase=nil;__L3.bladeOrderly();assert(table.concat(moves,",")=="10,11,12,13" and binds[1]=="Renova" and not a1723.State.bladeReceiverAtP14)
assert(joined==1 and not phase)
turn=true;__L3.bladeOrderly();assert(moves[#moves]==14 and a1723.State.bladeReceiverAtP14)
__L3.bladeOrderly();assert(#moves==5 and joined==1,"do not teleport an active walking carrier back to P14")
complete=true;__L3.bladeOrderly();assert(phase=="B3_TRAIN" and not a1723.State.bladeReceiverAtP14)
method="Quests";phase=nil;tbl308[1]={};moves={};binds={}
__L3.bladeOrderly();assert(phase=="B2_QUESTS1" and #moves==0 and #binds==0)
''')

    def test_down_waits_before_p9_and_scroom_branch_skips_shrine(self):
        move=self.part('__L3.bladeMovePoint=function', '__L3.bladeBagPickup=function')
        self.run_luau(r'''local __L3={bladeRoute={[9]="P9"},bladeWorker={},bladeStatus=function() end}
local LocalPlayer21={Character={}}
__L3.bladeWaitPoints={}
__L3.bladePointReached=function() return false end
local tbl303={true};local standing=false;local waits=0;local moved=0
__L3.bladeStanding=function() return standing end
local task={wait=function() waits+=1;assert(moved==0);standing=true end}
local near=function() return true end
local fn580=function() assert(standing);moved+=1;return true end
'''+move+r'''assert(__L3.bladeMovePoint(9,true) and waits==1 and moved==1)''')
        xp=self.part('__L3.bladeXP=function()', '__L3.bladeExitXP=function()')
        self.run_luau(r'''local __L3={bladeWorker={},bladeXPWaitStatus=function() return "waiting" end}
local tbl303={true};local tbl308={{}}
local LocalPlayer21={Character={}};local DateTime={now=function() return {UnixTimestampMillis=1} end}
local task={wait=function() end};local fn542=function() end
local pref="Automatic";local slot=nil;local moves={};local phase
__L3.bladeValue=function(_,d) return pref end
__L3.bladeWorkerTick=function() __L3.bladeFarmAssigned=slot end
__L3.bladeMovePoint=function(n) table.insert(moves,n);return true end
__L3.bladeStatus=function() end
__L3.bladePhase=function(p) phase=p;tbl308[1].phase=p end
__L3.bladeRelease=function() end
__L3.bladeScroomFarm=function() tbl308[1].phase="P6" end
'''+xp+r'''
__L3.bladeXP();assert(table.concat(moves,",")=="6,7,8" and not phase)
__L3.bladeXP();assert(#moves==3,"do not repeat approach while waiting")
pref="Zombie Scrooms";slot="scrooms";moves={};tbl308[1]={};__L3.bladeShrApproachCharacter=nil
__L3.bladeXP();assert(#moves==0 and phase=="B1_EXIT" and tbl308[1].bladeXPMethod=="scrooms")
''')

    def test_suppliers_detect_receiver_without_queue_record(self):
        ready=self.part('rotSupplier.masterReady=function', 'rotSupplier.saveSettings=function')
        self.run_luau(VEC+r'''
local now=10;local os={clock=function() return now end}
local rotSupplier={presenceRadius=6,receiverPoint=Vector3.new(-2076.978759765625,615.2067260742188,-759.8974609375)}
local LocalPlayer24={UserId=99};local position=rotSupplier.receiverPoint-Vector3.new(0,6,0)
local health=100;local grabbing=false;local knocked=false
local character={FindFirstChild=function(_,n)
 if n=="HumanoidRootPart" then return {Position=position} end
 if n=="Grabbing" then return grabbing and {} or nil end
end,FindFirstChildOfClass=function() return {Health=health} end}
local player={UserId=1,Character=character};local players={LocalPlayer24,player}
local getResult26={GetPlayers=function() return players end}
local v1345={HasTag=function(_,_,tag) return tag=="Knocked" and knocked end}
local channelResult={roster=function() return {} end}
'''+ready+r'''
assert(rotSupplier.owner==nil and rotSupplier.masterReady()==player,"presence must work without any queue or other-PC file")
position=Vector3.new(-2095.048095703125,620.0502319335938,-793.3778686523438);assert(not rotSupplier.masterReady())
position=rotSupplier.receiverPoint;grabbing=true;assert(not rotSupplier.masterReady());grabbing=false
knocked=true;assert(not rotSupplier.masterReady());knocked=false
health=0;assert(not rotSupplier.masterReady());health=100
position=rotSupplier.receiverPoint+Vector3.new(0,13,0);assert(not rotSupplier.masterReady())
position=rotSupplier.receiverPoint;assert(rotSupplier.masterReady(1)==player and not rotSupplier.masterReady(2))
-- A local supplier at the point must never become another supplier's Master.
now+=1;channelResult.roster=function() return {{userId=1,rotSupplier=true}} end
assert(not rotSupplier.masterReady())
now+=1;channelResult.roster=function() return {} end
assert(rotSupplier.masterReady()==player)
-- The standby point is outside the six-stud horizontal trigger.
position=Vector3.new(-2085.454589844,609.353881836,-754.801147461);assert(not rotSupplier.masterReady())
-- Ignore the local player's own character, even when no one else is present.
LocalPlayer24.Character=character;players={LocalPlayer24};position=rotSupplier.receiverPoint
assert(not rotSupplier.masterReady())
''')

    def test_wipe_happens_before_rejoin(self):
        flow=self.part('        local fn694 = function()', '        local fn695 = function()')
        self.run_luau(r'''
local tbl365={true};local events={};local lives=0
local LocalPlayer24={Character={}}
local rotSupplier={status={SetText=function() end}}
local a1849={State={getServerValue=function() return lives end}}
local fn690=function() return "ferryman" end
local fn691=function() table.insert(events,"wipe");lives=3 end
local fn688=function(afterWipe) assert(afterWipe and lives==3);table.insert(events,"rejoin");return true end
local fn686=function() return false end
local task={wait=function() end}
'''+flow+r'''
fn694();assert(table.concat(events,",")=="wipe,rejoin")
''')

    def test_wait_points_land_and_do_not_refly_after_gravity(self):
        movement=self.part('__L3.bladeWaitPoints=', '__L3.bladeBagPickup=function')
        self.run_luau(VEC+r'''
Vector3.zero=Vector3.new(0,0,0)
local __L3={bladeRoute={[4]=Vector3.new(5,20,5)},bladeWorker={},bladeStatus=function() end,bladeStanding=function() return true end}
local tbl303={true};local LocalPlayer21={};local newResult61={attachLock=true}
local root={Position=Vector3.new(0,20,0),Anchored=true};local state
local hum={SetStateEnabled=function(_,n,v) assert(n==5 and v) end,ChangeState=function(_,s) state=s end}
local char={FindFirstChild=function() return root end,FindFirstChildOfClass=function() return hum end}
LocalPlayer21.Character=char
local Toggles8={};local disabled=0
for _,name in {"Flight","BetterFlight","Noclip"} do
 local toggle={Value=true};toggle.SetValue=function(_,value) assert(not value);toggle.Value=value;disabled+=1 end;Toggles8[name]=toggle
end
local clipped=0;local fn499=function(c) assert(c==char);clipped+=1 end
local cleared=0;local sResult7={clearVeil=function() cleared+=1 end}
local Enum={HumanoidStateType={GettingUp=7}}
local task={wait=function() end};local moves=0
local fn580=function(points) moves+=1;root.Position=points[1];return true end
local near=function(p,r) return (root.Position-p).Magnitude<=r end
'''+movement+r'''
assert(__L3.bladeMovePoint(4,true))
assert(moves==1 and disabled==3 and clipped==1 and cleared==1 and newResult61.attachLock==nil)
assert(not root.Anchored and root.AssemblyLinearVelocity==Vector3.zero and state==7)
root.Position=Vector3.new(5,2,5)
for i=1,1000 do assert(__L3.bladeMovePoint(4,true)) end
assert(moves==1 and clipped==1,"waiting on the floor must not lift the account every tick")
root.Position=Vector3.new(30,2,5);assert(__L3.bladeMovePoint(4,true) and moves==2)
LocalPlayer21.Character={FindFirstChild=function() return root end}
root.Position=Vector3.new(5,2,5);assert(not __L3.bladePointReached(4),"arrival belongs to the old character")
''')

    def test_purchase_retries_are_serial_throttled_and_no_position_hold(self):
        purchase=self.part('__L3.bladeBuySword=function()', '-- Exact XP cell:')
        self.run_luau(r'''
local now=0;local os={clock=function() return now end};local task={wait=function(t) now+=t end}
local __L3={bladeRoute={[5]={}},bladeStatus=function() end,bladeMovePoint=function() return true end}
local tbl303={true};local sword=false;local fn591=function() return sword end
local getServerValue=function() return 100 end;local fn534=function() end
local flags={};local fn536=function(value) table.insert(flags,value) end
local detector={};local merchant={IsA=function() return false end,FindFirstChildWhichIsA=function() return detector end}
local HResult={nearestNPC=function() return merchant,0 end};local FResult={};local calls=0;local fail=false;local buy=false
FResult.run=function(_,answers,options)
 calls+=1;assert(answers[1]=="I'll buy it." and options.doneWhen==nil and options.holdPosition==false)
 assert(options.timeout==5 and options.maxReplays==0 and options.shouldRun())
 if fail then error("simulated failure") end
 if buy then sword=true;assert(not options.shouldRun()) end
end
'''+purchase+r'''
assert(not __L3.bladeBuySword() and calls==1 and not __L3.bladeSwordBusy and flags[#flags]==false)
assert(not __L3.bladeBuySword() and calls==1,"no immediate duplicate purchase")
now+=3;fail=true;assert(not __L3.bladeBuySword() and calls==2 and not __L3.bladeSwordBusy and flags[#flags]==false)
now+=3;fail=false;buy=true;assert(__L3.bladeBuySword() and calls==3)
assert(__L3.bladeBuySword() and calls==3,"inventory confirmation prevents another purchase")
''')

    def test_collection_touches_potions_without_moving_to_silver(self):
        collect=self.part('__L3.bladeCollect=function()', '__L3.bladePrepareLegacy=function()')
        self.run_luau(VEC+r'''
local __L3={};local root={Position=Vector3.new(0,0,0)}
local LocalPlayer21={Character={FindFirstChild=function() return root end}};local tbl303={true}
local money={Name="MoneyBag"};local potion={Name="ToolBag",Position=Vector3.new(5,0,0),FindFirstChild=function() return {FindFirstChild=function() return {Text="Health Potion"} end} end}
local thrown={GetChildren=function() return {money,potion} end};local v966={FindFirstChild=function() return thrown end}
local touches=0;local firetouchinterest=function(part,r,event) assert(part==potion and r==root);touches+=1 end
__L3.bladeSupplyRequirements=function() return {['Health Potion']=1} end
__L3.fn596=function(p) return p end;__L3.bladeCount=function() return 0 end
__L3.fn597=function() error("must not approach a bag") end;local v1013=function() error("must not fly back") end
'''+collect+r'''
__L3.bladeCollect();assert(touches==2)
__L3.bladeSupplyRequirements=function() return {} end;__L3.bladeCollect();assert(touches==2)
''')

    def test_minimum_setting_overrides_old_snapshot_and_uses_own_queue_readiness(self):
        value=self.part('__L3.bladeValue=function', '__L3.bladeSilverGoal=function')
        assignments=self.part('__L3.bladeAssignments=function', '__L3.bladeWorkerPath=')
        self.run_luau(r'''
local __L3={bladeRunConfig={BladeShrCount=50}};local Options8={BladeShrCount={Value=7}};local Toggles8={}
'''+value+assignments+r'''
assert(__L3.bladeValue("BladeShrCount",50)==7)
Options8.BladeShrCount.Value=23;assert(__L3.bladeValue("BladeShrCount",50)==23)
local roster={{userId=1,joined=1,stage="B1_XP",preference="Shriekers",shrAvailable=false},
 {userId=2,joined=2,stage="B1_XP",preference="Shriekers",shrAvailable=true}}
local a=__L3.bladeAssignments(roster);assert(not a[1] and a[2]=="shriekers")
''')

    def test_entry_starts_after_three_seconds_for_seven_full_shriekers(self):
        farm=self.part('__L3.bladeXPShriekers=function()', '__L3.bladeXP=function()')
        # Stop the extracted real routine immediately after its gate, before combat setup.
        gate=farm[:farm.index('          if not __L3.bladeMovePoint(9,true)')]+r'''
          return os.clock()
        end
'''
        self.run_luau(r'''
local clock=0;local os={clock=function() return clock end};local task={wait=function(t) clock+=t end}
local tbl303={true};local tbl308={{}};local count=6
local __L3={bladeFullHP=function(h) return h.Health>=h.MaxHealth end,bladeFarmAssigned="shriekers",bladeCellLoad=function() return {} end,bladeCellBounds=function() return {},{} end,
 bladeValue=function() return 7 end,bladeStanding=function() return true end,bladeStatus=function() end}
__L3.bladeShriekers=function()
 if clock>=1 then count=7 end
 local mobs={};for i=1,count do mobs[i]={hum={Health=200,MaxHealth=200}} end;return mobs
end
'''+gate+r'''
assert(__L3.bladeXPShriekers()==4,"seven mobs appear at t=1; enter at t=4, not at fifty mobs or after five seconds")
''')

    def test_training_waits_fifteen_seconds_counts_paid_skills_and_never_buys_fourth(self):
        training=self.part('__L3.bladeTrainingCount=function', '__L3.bladeStep=function')
        self.run_luau(VEC+r'''
local __L3={bladeRecoverGround=function() return true end,};local __L2={fn502=function(skills) return skills end,tbl279={"a","b","c"}}
local tbl271={"Pommel Strike","Action Surge","Plate Training","MercenaryCarry"}
local tbl303={true};local tbl308={{}};local LocalPlayer21={Character={}}
local clock=0;local os={clock=function() return clock end};local silver=0;local pendingAt
local task={wait=function(t)
 clock+=t
 if pendingAt and clock>=pendingAt then silver-=20;pendingAt=nil end
 if clock>=15 and silver==0 then silver=1000 end
end}
local getServerValue=function() return silver end;local fn542=function() end;local fn534=function() end
local nav=0;local binds=0;local land=0;local at=false
local fn580=function() nav+=1;at=true;return true end
local near=function() return at end
__L3.setInn=function() binds+=1;return true end
__L3.bladeLand=function() land+=1 end
__L3.bladeStanding=function() return true end
__L3.bladeStatus=function() end
__L3.bladeBagPickup=function() end
local HResult={nearestNPC=function() return {} end};local calls=0;local times={}
local FResult={run=function(_,answers,opts)
 calls+=1;times[calls]=clock
 assert(opts.allowAnswer(answers[#answers]))
 assert(not opts.allowAnswer(answers[#answers]),"a duplicate dialogue event cannot pay twice")
 assert(opts.maxReplays==0 and opts.holdPosition==false)
 if silver>0 then pendingAt=clock+2 end
end}
'''+training+r'''
assert(__L3.bladeAlfricTrain())
assert(calls==4 and nav==1 and binds==1 and land==1,"one failed attempt, then exactly three paid skills without a reset")
assert(tbl308[1].bladeTraining.alfric.confirmed==3 and silver==940)
assert(times[2]-times[1]>=15,"failed purchase retries after 15 seconds")
assert(times[3]-times[2]>=2 and times[4]-times[3]>=2,"wait for each delayed debit before buying again")
assert(__L3.bladeAlfricTrain() and calls==4 and nav==1,"completed base training cannot buy a fourth skill")
assert(__L3.bladeTrainPurchase("jagen","Jagen",{}, {"pay"},{"ultra"},1))
assert(calls==5 and tbl308[1].bladeTraining.jagen.confirmed==1)
''')

    def test_supplier_approach_uses_flight_and_cleans_it_up(self):
        flight=self.part('rotSupplier.flyTo=function', '        rotDelivery.closeDialogue=')
        self.run_luau(VEC+r'''
Vector3.zero=Vector3.new(0,0,0)
local player={UserId=1};local target={Position=Vector3.new(10,20,30)}
local root={Anchored=true};local char={};local LocalPlayer24={Character=char}
local rotSupplier={jailBlocked=function() return false end,masterReady=function(id) assert(id==1);return player,target end,status={SetText=function() end}}
local disconnected=0;local cleared=0;local clipped=0;local destination
local fn676=function() return {Disconnect=function() disconnected+=1 end} end
local fn677=function(p,speed) destination=p;assert(speed==100) end
local sResult10={root=function() return root end,humanoid=function() return nil end,
 clearVeil=function() cleared+=1 end,reclip=function(c) assert(c==char);clipped+=1 end}
'''+flight+r'''
assert(rotSupplier.approach(player));assert(destination.X==10 and destination.Y==22 and destination.Z==30)
assert(disconnected==1 and cleared==1 and clipped==1 and not root.Anchored)
''')

    def test_supplier_clicks_play_even_with_menu_placeholder_character(self):
        play=self.part('rotSupplier.ensurePlaying=function', '        local fn687 =')
        self.run_luau(r'''
local clock=0;local os={clock=function() return clock end};local task={wait=function(t) clock+=t end}
local tbl365={true};local menu=true;local clicks=0;local a1849={State={}}
local rotSupplier={status={SetText=function() end}}
local sResult10={root=function() return {} end}
local vResult6={startMenu=function() return menu end,clickPlay=function() clicks+=1;if clicks==3 then menu=false end end}
'''+play+r'''
assert(rotSupplier.ensurePlaying() and clicks==3)
menu=true;tbl365[1]=false;assert(not rotSupplier.ensurePlaying() and clicks==3)
''')

    def test_detection_queue_and_entry_with_33_and_50_mobs(self):
        detect=self.part('__L3.bladeFullHP=function', '__L3.bladeLockSetup=function')
        roster=self.part('__L3.bladeRoster=function', '__L3.bladeWorkerPath=')
        tick=self.part('__L3.bladeWorkerTick=function', '__L3.bladeRelease=function')
        xp=self.part('__L3.bladeXP=function()', '__L3.bladeExitXP=function()')
        farm=self.part('__L3.bladeXPShriekers=function()', '__L3.bladeXP=function()')
        gate=farm[:farm.index('          if not __L3.bladeMovePoint(9,true)')]+r'''
          enteredAt=os.clock()
          return true
        end
'''
        self.run_luau(VEC+r'''
local clock=0;local enteredAt;local os={clock=function() return clock end,time=function() return 100 end}
local task={wait=function(t) clock+=t or 0 end};local DateTime={now=function() return {UnixTimestampMillis=100000} end}
local LocalPlayer21={UserId=1,Name="test",Character={}}
local game={JobId="same-job"};local a1723={State={}}
local __L3={bladeWorker={},bladeWorkerPath="self.json",bladeShrApproachCharacter=LocalPlayer21.Character}
local tbl303={true};local tbl308={{phase="B1_XP"}};local fn542=function() end
local count=33;local minimum=33;local mobs={};local calls=0
for i=1,50 do
 local root={Position=Vector3.new(i%2==0 and -0.5 or 5,0,5),Size=Vector3.new(2,2,2)}
 local hum={Health=i==1 and 199.999 or 200,MaxHealth=200}
 local mob={Name=i..".Shrieker",PrimaryPart=root,
  FindFirstChild=function() return root end,FindFirstChildOfClass=function() return hum end}
 mobs[i]=mob
end
local live={GetChildren=function() local t={};for i=1,count do t[i]=mobs[i] end;return t end}
local v966={FindFirstChild=function() return live end}
__L3.bladeValue=function(name,default) if name=="BladeShrCount" then return minimum elseif name=="BladeFarm" then return "Shriekers" end;return default end
__L3.bladeCellLoad=function() return {} end
__L3.bladeCellBounds=function() return {minX=0,maxX=10,minZ=0,maxZ=10,minY=-6,maxY=6},Vector3.new(5,0,5) end
__L3.bladeEnabled=function() return true end
__L3.bladeStanding=function() return true end
__L3.bladeStatus=function() end
__L3.bladeSupplyAssignments=function() return nil end
__L3.bladePhase=function(phase) tbl308[1].phase=phase end
__L3.bladeRelease=function() error("must not release a valid entry") end
__L3.bladeIO={sharedList=function() return {} end,readJson=function() return nil end,
 sharedNow=function() return 100 end,sharedLease=function() return 8 end,
 writeJson=function() calls+=1;return true end,channel=function() return {roster=function() return {} end} end}
'''+detect+roster+tick+gate+xp+r'''
__L3.bladeXP()
assert(calls>=3 and tbl308[1].phase=="B1_EXIT" and enteredAt>=3 and enteredAt<4)
assert(__L3.bladeShrReport.count==33 and __L3.bladeShrReport.full==33,"boundary overlap and rounded full HP must count")
count=50;minimum=50;clock=0;enteredAt=nil;tbl308[1]={phase="B1_XP"};__L3.bladeWorker={}
__L3.bladeXP();assert(tbl308[1].phase=="B1_EXIT" and enteredAt>=3 and __L3.bladeShrReport.full==50)
-- A full sword hit must still block entry; HP tolerance only handles rounding noise.
mobs[1].FindFirstChildOfClass=function() return {Health=192,MaxHealth=200} end
__L3.bladeShriekers();assert(__L3.bladeShrReport.full==49)
assert(__L3.bladeXPWaitStatus():find("aguardando HP cheio",1,true))
-- Mobs wholly outside this cell must not be counted, even when nearby.
mobs[2].PrimaryPart.Position=Vector3.new(15,0,5)
__L3.bladeShriekers();assert(__L3.bladeShrReport.count==49 and __L3.bladeShrReport.outside==1)
assert(__L3.bladeXPWaitStatus():find("faltam alvos dentro da cela",1,true))
''')


    def test_reserved_shrieker_entry_does_not_wait_for_danger_to_clear(self):
        wait=self.part('local fn539 = function()', '        local fn540 =')
        self.run_luau(r'''
local __L3={bladeRunConfig={},bladeFarmAssigned="shriekers"};local tbl308={{phase="B1_XP"}};local tbl303={true}
local nearby=true;local fn537=function() return true end;local fn538=function() return nearby end
local waits=0;local task={wait=function() waits+=1;nearby=false end}
'''+wait+r'''
fn539();assert(waits==0,"Danger and a nearby necro must not prevent entry into the reserved combat farm")
__L3.bladeFarmAssigned=nil;fn539();assert(waits==1,"unreserved movement keeps its existing wait")
''')

    def test_aim_sweep_matches_brute_force_without_quadratic_cone_checks(self):
        aim=self.part('__L3.bladeConeCount=function', '__L3.bladeAttack=function')
        self.run_luau(VEC+r'''
local __L3={bladeValue=function(name,d) if name=="BladeM1Step" then return 0 end;return d end}
'''+aim+r'''
local count=__L3.bladeConeCount;local calls=0
__L3.bladeConeCount=function(...) calls+=1;return count(...) end
math.randomseed(2026)
local origin=Vector3.new(0,0,0);local look=Vector3.new(0,0,-1);local half=math.rad(55)
for trial=1,80 do
 local targets={};local angles={0}
 for i=1,35 do
  local angle=math.random()*math.pi*2;local radius=math.random()*7
  targets[i]={Position=Vector3.new(math.sin(angle)*radius,0,-math.cos(angle)*radius)}
  for _,a in {angle,angle-half,angle+half} do table.insert(angles,a) end
 end
 targets[#targets+1]={Position=origin}
 local expected=0
 for _,angle in angles do expected=math.max(expected,count(origin,Vector3.new(math.sin(angle),0,-math.cos(angle)),targets,8,half)) end
 local plan=__L3.bladeAimPlan(origin,origin,look,targets,{},function() return false end,function() return true end)
 assert(plan.count==expected,"coverage changed")
 assert(count(origin,plan.direction,targets,8,half)==plan.count)
end
assert(calls==80,"the sweep should check the initial direction once per position, not every angle against every target")
''')

    def test_detached_mob_health_listeners_are_pruned_during_farm(self):
        farm=self.part('__L3.bladeXPShriekers=function()', '__L3.bladeXP=function()')
        start=farm.index('          local connections,watched=')
        end=farm.index('          local targets=function()')
        self.run_luau(r'''
local clock=0;local os={clock=function() return clock end}
local save={};local tbl303={true};local bounds={};local fn542=function() end
local live={};local v966={FindFirstChild=function() return live end}
local mobs={};local __L3={bladeShriekers=function() return mobs end}
local all={}
local function mob()
 local entry={disconnected=false};all[#all+1]=entry
 local h={Health=200,HealthChanged={Connect=function() return {Disconnect=function() entry.disconnected=true end} end}}
 return {hum=h,model={Parent=live},root={Position={}}}
end
mobs={mob()}
'''+farm[start:end]+r'''
for i=1,1000 do
 mobs[1].model.Parent=nil;mobs={mob()};clock+=0.5;refresh()
 local n=0;for _ in connections do n+=1 end;assert(n==1,"retained a removed mob connection")
end
for i=1,#all-1 do assert(all[i].disconnected) end
''')

    def test_stacked_shriekers_count_without_including_neighbor_cell(self):
        membership=self.part('__L3.bladeMobInCell=function', '__L3.bladeShriekers=function')
        self.run_luau(VEC+r'''
local __L3={}
'''+membership+r'''
local bounds={minX=0,maxX=10,minZ=0,maxZ=10,minY=-6,maxY=6}
assert(__L3.bladeMobInCell({Position=Vector3.new(5,14,5),Size=Vector3.new(2,2,2)},bounds),"spawned mobs stacked above another mob still belong to the cell")
assert(__L3.bladeMobInCell({Position=Vector3.new(-1.5,0,5),Size=Vector3.new(2,2,2)},bounds))
assert(not __L3.bladeMobInCell({Position=Vector3.new(20,0,5),Size=Vector3.new(2,2,2)},bounds))
''')

    def test_draug_visit_binds_then_talks_and_is_not_repeated(self):
        draug=self.part('__L3.bladeDraugVisit=function()', '__L3.bladeTrainingCount=function')
        self.run_luau(VEC+r'''
local __L3={bladeStatus=function() end};local __L2={tbl278={"Welcome back"}}
local tbl308={{}};local tbl303={true};local clock=0;local os={clock=function() return clock end}
local at=false;local events={};local accept=false
__L3.setInn=function(inn) assert(inn=="Castle Sanctuary");table.insert(events,"spawn");tbl308[1].boundInn=inn;return true end
local fn580=function() at=true;table.insert(events,"move");return true end
local near=function() return at end
__L3.bladeLand=function() table.insert(events,"land") end
__L3.bladeTrainWait=function() table.insert(events,"retry") end
local HResult={nearestNPC=function(name) assert(name=="Draug");return {} end}
local FResult={run=function(_,answers,opts) assert(answers[1]=="Thank you." and opts.holdPosition==false);table.insert(events,"talk");return accept end}
local fn542=function() end
'''+draug+r'''
assert(not __L3.bladeDraugVisit() and table.concat(events,",")=="spawn,move,land,talk,retry")
accept=true;assert(__L3.bladeDraugVisit() and tbl308[1].done.p6_draug and tbl308[1].bladeDraugDone)
local n=#events;assert(__L3.bladeDraugVisit() and #events==n)
''')
        ultra=self.part('__L3.fn638 = function()', 'fn534("P7: section 1')
        self.assertLess(ultra.index('bladeDraugVisit()'),ultra.index('bladeTrainerApproach("jagen"'))

    def test_core_hooks_and_respawn_event_cleanup_across_reloads(self):
        core=self.part('local fn44 = function()', '    tbl44.f = function()')
        self.run_luau(r'''
local __bootSession={};local tbl44={};local activeConnections=0;local replacements={};local fail=false;local count=0
local fire=function() end;local destroy=function() end
local workspace={Destroy=destroy};local Instance={new=function() return {FireServer=fire} end}
local connect={Connect=function(_,fn) activeConnections+=1;local on=true;return {Disconnect=function() if on then activeConnections-=1;on=false end end} end}
local player={CharacterAdded=connect};local services={Players={LocalPlayer=player},RunService={}}
tbl44.a=function() return services end;tbl44.e=function() return {keyHandlerEnabled=function() return false end} end
local getgenv=function() return {} end;local checkcaller=function() return true end
local newcclosure=function(fn) return fn end;local islclosure=function() return false end;local getupvalues=function() return {} end
local hookfunction=function(target,replacement)
 count+=1;if fail and target==coroutine.wrap then error("simulated failed hook") end
 local original=replacements[target] or target;replacements[target]=replacement;return original
end
local task={spawn=function(fn) fn() end,wait=function() end}
'''+core+r'''
for i=1,100 do
 fn44()("Normal");assert(activeConnections==1)
 assert(replacements[destroy]~=destroy and replacements[fire]~=fire)
 __bootSession.coreCleanup();__bootSession.coreCleanup()
 assert(activeConnections==0 and replacements[destroy]==destroy and replacements[fire]==fire and replacements[coroutine.wrap]==coroutine.wrap)
end
fail=true;assert(not pcall(fn44(),"Normal"));fail=false
__bootSession.coreCleanup();assert(activeConnections==0 and replacements[destroy]==destroy and replacements[fire]==fire)
''')

    def test_loader_rejects_concurrent_start_and_allows_reload_after_unload(self):
        loader=(ROOT/'loader.lua').read_text()
        self.run_luau(r'''
local env={};local getgenv=function() return env end
local warnings=0;local warn=function() warnings+=1 end
local downloads,compiles,runs=0,0,0;local nested;local broken=false
local game={JobId="same-job",IsLoaded=function() return true end}
local loadstring=function(source)
 compiles+=1;if broken then return nil,"compile failure" end
 return function()
  runs+=1;env.__BLADE23_SESSION.state="running"
  env.__BLADE23_SESSION.library={ScreenGui={Parent={}}}
  return true
 end
end
local function execute()
'''+loader+r'''
end
game.HttpGet=function()
 downloads+=1;nested=execute();assert(nested==false,"concurrent load must return before another download")
 return "runtime"
end
assert(execute() and downloads==1 and compiles==1 and runs==1)
assert(not execute() and downloads==1 and compiles==1)
env.__BLADE23_SESSION.state="unloaded"
assert(execute() and downloads==2 and compiles==2 and runs==2)
env.__BLADE23_SESSION.state="unloaded";broken=true
assert(not execute() and env.__BLADE23_SESSION.state=="failed")
broken=false;assert(execute() and runs==3)
''')

    def test_startup_memory_journal_is_bounded_and_keeps_last_phase(self):
        startup=self.source[:self.source.index('local __UI_FILES =')]
        self.run_luau(r'''
local env={};local getgenv=function() return env end
local game={JobId="job",PlaceId=1,GetService=function(_,name)
 if name=="Stats" then return {GetTotalMemoryUsageMb=function() return 1234.5 end} end
 return {JSONEncode=function() return "report" end}
end}
local gcinfo=function() return 65536 end;local identifyexecutor=function() return "test-executor" end
local writes=0;local writefile=function() writes+=1 end
'''+startup+r'''
__bootSession.state="running";__bootMark("ready")
for i=1,1000 do __bootMark("sample",true) end
assert(#__bootSession.report.samples==64 and __bootSession.report.phase=="ready")
assert(__bootSession.report.samples[1].luaMB==64 and __bootSession.report.samples[1].clientMB==1234.5)
assert(__bootSession.report.executor=="test-executor" and writes==1002)
''')

    def test_unload_is_reentrant_and_releases_callback_references(self):
        unload=self.part('function Library:Unload()', 'Library:GiveSignal(UserInputService.WindowFocused:')
        self.run_luau(r'''
local env={};local getgenv=function() return env end
local Library={UnloadSignals={},Signals={}};local calls=0;local destroyed=0
function Library:SafeCallback(fn) fn() end
local RunService={UnbindFromRenderStep=function() end}
local UserInputService={};local OriginalMouseIconEnabled=true
local ScreenGui={Destroy=function() destroyed+=1 end};local Cursor;local CursorOutline;local DimState={}
for _,name in {"Toggles","Options","Registry","Tabs","KeybindRows","SearchIndex","SearchBoxes"} do Library[name]={} end
local stopped=false
Library.BeforeUnload=function() stopped=true end
Library.UnloadSignals[1]=function() assert(stopped);calls+=1;Library:Unload() end
'''+unload+r'''
Library:Unload();Library:Unload()
assert(calls==1 and destroyed==1 and #Library.UnloadSignals==0 and Library.Unloaded)
''')

    def test_plain_punch_works_at_twenty_fps_without_charging(self):
        plain=self.part('__L3.bladePlainPunch=function', '__L3.bladeManaPunch=function')
        self.run_luau(r'''
local __L3={};local clock=0;local os={clock=function() return clock end}
local tool={};local hum={UnequipTools=function() tool=nil end}
local character={FindFirstChild=function() end,FindFirstChildOfClass=function() return hum end,FindFirstChildWhichIsA=function() return tool end}
local LocalPlayer21={Character=character};local attacks=0;local releases=0;local pending
local a1723={State={mana={chargeUntil=function() error("ordinary punch must never charge mana") end,decharge=function() releases+=1 end}}}
local land=true
local fn577=function() assert(not tool);attacks+=1;if land then pending=clock+0.1 end end
local task={wait=function(t)
 clock+=math.max(0.05,math.ceil((t or 0)/0.05)*0.05)
 if pending and clock>=pending then __L3.bladeUnlockAwaiting=false;pending=nil end
end}
'''+plain+r'''
for i=1,3 do assert(__L3.bladePlainPunch(function() return true end)) end
assert(attacks==3 and releases==6 and __L3.bladeUnlockAwaiting==nil)
land=false;assert(not __L3.bladePlainPunch(function() return true end) and clock<2.1)
assert(not __L3.bladePlainPunch(function() return false end) and attacks==4)
''')

    def test_explicit_allies_and_rot_alts_override_enemy_filter_for_progression(self):
        friendly=self.part('__L2.fn512 = function', '      __L2.fn513 = function')
        self.run_luau(r'''
local __L2={}
'''+friendly+r'''
local alice={UserId=10,Name="Alice"};local rot={UserId=20,Name="RotVictim"};local enemy={UserId=30,Name="Enemy"}
local app={State={isFriend=function(p) return p==alice end,isFriendly=function() return false end},Library={Options={RotAlts={Value={RotVictim=true}}}}}
assert(__L2.fn512(app,alice));assert(__L2.fn512(app,rot));assert(not __L2.fn512(app,enemy))
app.State.bladeRunAlts={["30"]=true};assert(__L2.fn512(app,enemy))
app.State.bladeRunAlts={};app.State.bladeTeam={[20]=true};assert(__L2.fn512(app,rot))
assert(not __L2.fn512(app,nil))
''')


    def test_server_ally_selector_keeps_saved_offline_ids_and_refreshes_without_erasing(self):
        refresh=self.part('local alliesUpdating=false', '        local toggleFriend')
        ui=self.part('alliesUpdating=true -- AddDropdown', '        local allyBox=')
        self.run_luau(r'''
local res464={[42]="Offline"};local Options17={};local saved;local events={};local self={UserId=1,Name="Self"};local alice={UserId=10,Name="Alice"}
local LocalPlayer33=self;local players={self,alice}
local signal={Connect=function(_,fn) table.insert(events,fn);return {} end}
local getResult42={GetPlayers=function() return players end,PlayerAdded=signal,PlayerRemoving=signal}
local fn1094=function(value) saved=table.clone(value) end
local task={defer=function(fn) fn() end}
local group={SetVisible=function() end,AddLabel=function() end,AddButton=function() end}
function group:AddDropdown(name,settings)
 local option={Value={},SetValues=function(obj,values) obj.Values=values end}
 function option:SetValue(value) self.Value=value;settings.Callback(value) end
 Options17[name]=option;settings.Callback(settings.Default)
end
local a11260={State={},Tabs={Allies={AddRightGroupbox=function() return group end}},Maid={Give=function() end},SaveManager={SetIgnoreIndexes=function() end}}
'''+refresh+ui+r'''
fn1104()
assert(res464[42]=="Offline","constructing dropdown must not erase saved friends")
assert(Options17.ServerAllies.Value["Offline [42]"])
a11260.State.loadingConfig=true
Options17.ServerAllies:SetValue({["Alice [10]"]=true,["Offline [42]"]=true})
assert(saved[10]=="Alice" and saved[42]=="Offline","loading a profile must update effective allies, not only the dropdown")
a11260.State.loadingConfig=false
players={self};fn1104()
assert(Options17.ServerAllies.Value["Alice [10]"] and res464[10]=="Alice")
Options17.ServerAllies:SetValue({})
assert(next(saved)==nil and next(res464)==nil)
''')


    def test_threat_settings_are_independent_between_gaia_and_khei(self):
        helpers=self.part('__L3.bladeThreatDistance=function()', '        __L3.bladeEnabled=function()')
        self.run_luau(r'''
local __L3={};local a1723={State={}};local __L2={fn512=function() return false end};local num274=3541987450;local game={PlaceId=5208655184}
local Options8={ProgProximity={Value=120},ProgKheiProximity={Value=650}}
local Toggles8={ProgStayInServer={Value=true},ProgKheiStayInServer={Value=false}}
'''+helpers+r'''
assert(__L3.bladeThreatDistance()==120 and __L3.bladeStayHere())
game.PlaceId=num274;assert(__L3.bladeThreatDistance()==650 and not __L3.bladeStayHere())
Options8.ProgKheiProximity.Value=0;assert(__L3.bladeThreatDistance()==0)
''')


    def test_menu_pause_waits_for_old_worker_and_manual_play_preserving_progress(self):
        pause=self.part('__L3.bladeRestoreXPWait=function(pause)', '        -- Shared safety exit used by termination')
        self.run_luau(r'''
local __L3={kheiAllowed=function() return true end,bladeCoreRunning=true,progStatusLabel={SetText=function() end},bladeLand=function() end}
local tbl303={true};local tbl307={};local tbl308={};local Toggles8={};local game={JobId="job",PlaceId=1};local num274=2
local save={phase="B1_XP",bladeDamage=4000,bladeFistDamage=0,bladeUnlockHits=2};local saves=0;local resumes=0;local menu=false;local spawned=false;local forced=0
local a1723={State={mana={decharge=function() end}}}
local stored={};local qResult3={get=function(key) return stored[key] end,set=function(key,value) stored[key]=value end}
local fn531=function() end;local fn532=function() end;local fn542=function() saves+=1 end
local fn497=function() return spawned end
local v1009=function() tbl303[1]=false;stored.khei_run=nil end
local jobs={};local task={spawn=function(fn) table.insert(jobs,coroutine.create(fn)) end,wait=function() coroutine.yield() end}
local function step() for _,thread in table.clone(jobs) do if coroutine.status(thread)~="dead" then local ok,err=coroutine.resume(thread);assert(ok,err) end end end
local vResult5={forceMenu=function(active) assert(active() and not __L3.bladeCoreRunning and not tbl303[1]);forced+=1;menu=true;return true end,startMenu=function() return menu end}
__L3.fn648=function(resume)
 assert(resume and save.bladeDamage==4000 and save.bladeUnlockHits==2 and save.phase=="B1_XP")
 resumes+=1;tbl303[1]=true
end
'''+pause+r'''
assert(__L3.bladePauseForMenu("Enemy"));assert(not __L3.bladePauseForMenu("Enemy again"))
step();assert(forced==0 and resumes==0 and a1723.State.bladeManualMenu)
__L3.bladeCoreRunning=false;step();assert(forced==1 and resumes==0 and saves==1)
for i=1,10 do step() end;assert(resumes==0,"must not press Play automatically")
menu=false;step();assert(resumes==0,"wait until character has spawned")
spawned=true;step();assert(resumes==1 and __L3.bladeMenuPause==nil and not a1723.State.bladeManualMenu)
step();assert(resumes==1,"only one resumed worker")
assert(__L3.bladePauseForMenu("Enemy"));step();assert(menu)
__L3.bladeMenuPause=nil;a1723.State.bladeManualMenu=false;menu=false;step();assert(resumes==1,"Stop cancels pending resume")
-- A Gaia-to-Khei handoff resumes its own stage rather than restarting a completed Gaia run.
tbl303[1]=true;stored.khei_run="true";spawned=true
local handoffs=0;a1723.State.progKheiHandoff=function(resume) assert(resume and stored.khei_run=="true");handoffs+=1 end
assert(__L3.bladePauseForMenu("Illusionist"));step();menu=false;step();assert(handoffs==1 and resumes==1)
''')


    def test_stay_server_menus_even_if_blade_hops_are_disabled(self):
        action=self.part('local fn558 = function(', '        local fn559 = function()')
        self.run_luau(r'''
local game={PlaceId=1};local num274=2
local tbl303={true};local tbl304={false};local __L3={bladeEnabled=function() return true end,bladeValue=function() return false end}
local stays=true;local pauses=0;local hops=0
__L3.bladeStayHere=function() return stays end;__L3.bladePauseForMenu=function() pauses+=1;return true end
local fn557=function() hops+=1;return true end
'''+action+r'''
assert(fn558("Enemy") and pauses==1 and hops==0)
stays=false;assert(not fn558("Enemy") and hops==0)
__L3.bladeValue=function() return true end;assert(fn558("Enemy") and hops==1)
''')


    def test_illusionist_super_menu_and_world_skip_settings(self):
        detect=self.part('local fn563 = function(', '        local fn564 = function(')
        self.run_luau(r'''
local tbl303={true};local LocalPlayer21={};local enemy={Name="Illu",Character={}};local game={PlaceId=1};local num274=2
local a1723={State={}};local __L2={fn512=function() return false end};local super=false;local fn562=function() return super end
local fn553=function() return false end;local GResult={isIllusionist=function() return true end}
local Toggles8={ProgSkipIllusionist={Value=false},ProgMenuIllusionistSuper={Value=true},ProgKheiSkipIllusionist={Value=false}}
local menus=0;local reactions=0;local __L3={bladePauseForMenu=function() menus+=1;return true end,bladeThreatDistance=function() return 50 end}
local fn549=function(p) return p.Name end;local fn558=function() reactions+=1;return true end
'''+detect+r'''
assert(not fn563(enemy,true) and menus==0)
super=true;assert(fn563(enemy,true) and menus==1 and reactions==0)
game.PlaceId=num274;assert(not fn563(enemy,true) and menus==1)
Toggles8.ProgKheiSkipIllusionist.Value=true;assert(fn563(enemy,true) and reactions==1)
__L2.fn512=function() return true end;assert(not fn563(enemy,true) and reactions==1)
''')


    def test_proximity_watcher_keeps_stay_checks_and_excludes_allies_even_in_danger(self):
        start='function(X, D, j, I, l, Z, g, x, i, y, Q, A, F, n, c, Y, f, r, H, e, h, q, s, proximityDistance)'
        native=self.part(start,'  function(X, D, j)')
        native=native.rstrip().removesuffix(',')
        self.run_luau(VEC+r'''
local tick=function() return 100 end
local reported=0;local ally={Name="Ally"};local enemy={Name="Enemy"}
local function character(x) return {FindFirstChild=function(_,key) if key=="HumanoidRootPart" then return {Position=Vector3.new(x,0,0)} end end} end
ally.Character=character(5);enemy.Character=character(20)
local self={Character=character(0)};local players={GetPlayers=function() return {self,ally,enemy} end}
local factory='''+native+r'''
local watcher=factory({HasTag=function() return true end},self,{ProgProximity={Value=0}},100,players,{RANGE={opalHold=0},allowed=function() return false end},{ProgStayInServer={Value=true}},function() end,{},function() end,function(_,p) return p==ally end,function(p) return p.Name end,{function() end},{0},{},function() return 0 end,function(reason) reported+=1;assert(reason:find("Enemy",1,true)) end,{0},{true},{0},{0},{true},function() return true end,function() return 50 end)
watcher(0.1);assert(reported==1)
''')


    def test_only_manual_stop_cancels_menu_pause_while_previous_stage_unwinds(self):
        stop=self.part('v1009 = function(a1824)', '        __L3.bladePauseForMenu=function(reason)')
        self.run_luau(r'''
local qResult3={remove=function() end}
local v1009;local tbl303={false};local __L3={bladeMenuPause={},bladePausing=false,kheiManualRequested=true};local a1723={State={bladeManualMenu=true}}
local fn531=function() end;local fn532=function() end
'''+stop+r'''
v1009();assert(__L3.kheiManualRequested and __L3.bladeMenuPause and a1723.State.bladeManualMenu)
v1009(true);assert(__L3.bladeMenuPause==nil and not a1723.State.bladeManualMenu)
''')


    def test_config_roundtrip_restores_alts_and_allies_including_offline_and_empty_lists(self):
        parser=self.part('        Dropdown = {', '        ColorPicker = {')
        methods=self.part('    function SaveManager:ReadConfig(', '    function SaveManager:Delete(name)')
        setter=self.part('function Dropdown:SetValue(value)', '\tfunction Dropdown:GetValue()')
        self.assertNotIn('"RotAlts"',self.part('local tbl732 = {','        for i135'))
        self.assertNotIn('SetIgnoreIndexes({"ServerAllies"})',self.source)
        self.run_luau(r'''
local function clone(x) if type(x)~="table" then return x end;local t={};for k,v in x do t[k]=clone(v) end;return t end
local disk={};local encoded
local HttpService={JSONEncode=function(_,data) encoded=clone(data);return "json" end,JSONDecode=function() return clone(encoded) end}
local writefile=function(path,value) disk[path]=value end;local readfile=function(path) return disk[path] end;local isfile=function(path) return disk[path]~=nil end
local task={spawn=function(fn,...) fn(...) end,wait=function() end}
local SaveManager={Folder="sentinel",Ignore={},Library={Toggles={},Options={}},CheckFolderTree=function() end,CheckSubFolder=function() return false end}
local function option(values,value)
 local Dropdown={Type="Dropdown",Multi=true,Values=values,Value=value,Display=function() end,SetValues=function(obj,new) obj.Values=new end}
 local fire=function() end
'''+setter+r'''
 return Dropdown
end
SaveManager.Parser={
'''+parser+r'''
}
'''+methods+r'''
local alts=option({"CurrentAlt"},{OfflineAlt=true})
local allies=option({"Online [10]"},{["Offline [42]"]=true})
SaveManager.Library.Options={RotAlts=alts,ServerAllies=allies}
assert(SaveManager:Save("Bots"))
alts.Value={};allies.Value={}
assert(SaveManager:Load("Bots"))
assert(alts.Value.OfflineAlt and allies.Value["Offline [42]"])
assert(table.find(alts.Values,"OfflineAlt") and table.find(allies.Values,"Offline [42]"))
-- Saving an intentionally empty profile clears the lists when loaded later.
alts.Value={};allies.Value={};assert(SaveManager:Save("Empty"))
alts.Value.CurrentAlt=true;allies.Value["Online [10]"]=true
assert(SaveManager:Load("Empty") and next(alts.Value)==nil and next(allies.Value)==nil)
''')


    def test_rot_refresh_preserves_offline_selection_and_supplier_role_does_not_clear_it(self):
        refresh=self.part('local function rotRefreshPlayers()', '        local function rotCollectSelected()')
        role=self.part('local fn670 = function()', '        local fn671 = function()')
        self.assertNotIn('Options9.RotAlts:SetValue({})',self.source)
        self.run_luau(r'''
local Options9={RotAlts={Value={OfflineAlt=true},SetValues=function(obj,values) obj.Values=values end}}
local LocalPlayer24={Name="Me"};local getResult26={GetPlayers=function() return {LocalPlayer24,{Name="OnlineAlt"}} end}
local tbl368={};local tbl369={};local rotSupplier={explicitSupplier=true};local a1849={State={}}
'''+refresh+role+r'''
rotRefreshPlayers()
assert(Options9.RotAlts.Value.OfflineAlt and table.find(Options9.RotAlts.Values,"OfflineAlt"))
assert(not fn670(),"supplier role must not turn into a carrier just because a saved config has alts")
rotSupplier.explicitSupplier=false;assert(fn670(),"receiver uses the preserved selection")
rotSupplier.explicitSupplier=true;a1849.State.bladeRunAlts={OfflineAlt=true};assert(fn670(),"active Sigil receiver config remains authoritative")
''')



    def test_blade_autosave_restores_all_control_types_and_never_starts_workers(self):
        prefs=self.part('        local bladePrefs={', '        local function allowBladeProfileSettings()')
        parsers=self.part('    SaveManager.Parser = {', '    function SaveManager:SetLibrary(library)')
        io=self.part('    function SaveManager:ReadConfig(', '    function SaveManager:Save(name)')
        self.run_luau(r'''
local function clone(x) if type(x)~="table" then return x end;local t={};for k,v in x do t[k]=clone(v) end;return t end
local function encode(x)
 if type(x)~="table" then return tostring(x) end
 local keys={};for k in x do table.insert(keys,k) end;table.sort(keys,function(a,b) return tostring(a)<tostring(b) end)
 local out={};for _,k in keys do table.insert(out,tostring(k)..":"..encode(x[k])) end;return "{"..table.concat(out,"|").."}"
end
local dataByJSON,disk={},{};local writes=0;local warnings=0
local http={JSONEncode=function(_,data) local json=encode(data);dataByJSON[json]=clone(data);return json end,JSONDecode=function(_,json) assert(dataByJSON[json],"bad json");return clone(dataByJSON[json]) end}
local task={wait=function() end}
local game={GetService=function(_,name) if name=="Players" then return {LocalPlayer={UserId=123}} end;return http end}
local warn=function() warnings+=1 end
local isfile=function(path) return disk[path]~=nil end;local readfile=function(path) return disk[path] end
local writefile=function(path,value) if path:sub(-5)==".json" then writes+=1 end;disk[path]=value end
local delfile=function(path) disk[path]=nil end
local isfolder=function() return true end;local makefolder=function() end
local tab={};local a11542={Tabs={Blade23={Container=tab}},State={}}
local function color(hex) return {hex=hex,ToHex=function(self) return self.hex end} end
local Color3={fromHex=color}
local function control(kind,value,inside)
 local c={Type=kind,Value=value,Values={"Online"},Mode="Press",Modifiers={"Ctrl"},Transparency=0.3}
 c.ConfigInstance={IsDescendantOf=function(_,container) return inside~=false and container==tab end}
 c.SetValues=function(self,v) self.Values=v end
 c.SetValue=function(self,v) if kind=="Slider" then self.Value=tonumber(v) elseif kind=="KeyPicker" then self.Value=v[1];self.Mode=v[2];self.Modifiers=v[3] else self.Value=v end end
 c.SetValueRGB=function(self,v,alpha) self.Value=v;self.Transparency=alpha end
 return c
end
local Library23={Toggles={Stay=control("Toggle",true),RotBotEnabled=control("Toggle",true),RotReceiverQueue=control("Toggle",true)},Options={
 Speed=control("Slider",100),Text=control("Input","url"),RotAlts=control("Dropdown",{Offline=true}),ServerAllies=control("Dropdown",{["Friend [42]"]=true}),
 Stop=control("KeyPicker","F8"),Tint=control("ColorPicker",color("abcdef")),OtherTab=control("Input","outside",false)}}
Library23.Options.RotAlts.Multi=true;Library23.Options.ServerAllies.Multi=true
local SaveManager={Library=Library23};local HttpService=http
'''+io+parsers+prefs+r'''
assert(bladePrefs.file:find("123",1,true))
bladePrefs.ready=true;assert(bladePrefs.save() and writes==1)
assert(bladePrefs.save() and writes==1,"unchanged settings must not keep writing files")
local saved=clone(dataByJSON[disk[bladePrefs.file]])
for _,row in saved.objects do assert(row.idx~="RotBotEnabled" and row.idx~="RotReceiverQueue" and row.idx~="OtherTab") end
assert(#saved.objects==7,"all Blade control types, including keys, colors, offline selections")
Library23.Toggles.Stay.Value=false;Library23.Toggles.RotBotEnabled.Value=false;Library23.Toggles.RotReceiverQueue.Value=false
Library23.Options.Speed.Value=1;Library23.Options.Text.Value="changed";Library23.Options.RotAlts.Value={};Library23.Options.ServerAllies.Value={}
Library23.Options.Stop.Value="F1";Library23.Options.Tint.Value=color("000000")
assert(bladePrefs.restore() and a11542.State.bladeProfileLoaded and not a11542.State.loadingConfig)
assert(Library23.Toggles.Stay.Value and not Library23.Toggles.RotBotEnabled.Value and not Library23.Toggles.RotReceiverQueue.Value)
assert(Library23.Options.Speed.Value==100 and Library23.Options.Text.Value=="url")
assert(Library23.Options.RotAlts.Value.Offline and table.find(Library23.Options.RotAlts.Values,"Offline"))
assert(Library23.Options.ServerAllies.Value["Friend [42]"] and Library23.Options.Stop.Value=="F8" and Library23.Options.Stop.Mode=="Press")
assert(Library23.Options.Tint.Value.hex=="abcdef" and Library23.Options.Tint.Transparency==0.3)
a11542.State.loadingConfig=true;Library23.Options.Text.Value="pending";bladePrefs.save();assert(writes==1)
a11542.State.loadingConfig=false;bladePrefs.save();assert(writes==2)
Library23.Options.RotAlts.Value={};Library23.Options.ServerAllies.Value={};bladePrefs.save()
Library23.Options.RotAlts.Value={Someone=true};Library23.Options.ServerAllies.Value={Someone=true};bladePrefs.restore()
assert(next(Library23.Options.RotAlts.Value)==nil and next(Library23.Options.ServerAllies.Value)==nil)
disk[bladePrefs.file]="invalid";disk[bladePrefs.file..".bak"]=nil
assert(not bladePrefs.restore() and disk[bladePrefs.file]=="invalid" and warnings==1)
''')

    def test_latest_blade_preferences_are_loaded_before_workers_and_not_overwritten_by_legacy(self):
        startup=self.part('        SaveManager:BuildConfigSection(Settings,', '        if cond50 and Library23.Toggles.ExecuteOnServerhop then')
        self.assertLess(startup.index('SaveManager:LoadAutoloadConfig()'),startup.index('bladePrefs.restore()'))
        self.assertLess(startup.index('bladePrefs.restore()'),startup.index('a11542.State.notificationsReady = true'))
        legacy=self.part('__L3.fn650 = function()', '        __L3.hiddenSetup=')
        self.assertIn('if a1723.State.bladeProfileLoaded then return end',legacy)
        self.assertNotIn('MapPoints = CreateWindowResult:AddTab',self.source)
        self.assertNotIn('pointsUI=',self.source)

    def test_leaderboard_can_map_rows_without_executor_introspection(self):
        helper=self.part('        local function leaderboardPlayerFromLabel(label)', '        local fn1063 = function(')
        self.run_luau(r'''
local alice={Name="Alice",UserId=1};local bob={Name="Bob",UserId=2}
local getResult41={GetPlayers=function() return {alice,bob} end,GetPlayerByUserId=function(_,id) return id==1 and alice or id==2 and bob end}
local names={[alice]="Rogue One",[bob]="Rogue Two"};local fn1036=function(player) return names[player] end
local function label(name,text,id) return {Name=name,Text=text,GetAttribute=function(_,key) if key=="UserId" then return id end end} end
'''+helper+r'''
assert(leaderboardPlayerFromLabel(label("Row","<b>Alice</b>"))==alice)
assert(leaderboardPlayerFromLabel(label("Row","Rogue Two"))==bob)
assert(leaderboardPlayerFromLabel(label("Row","whatever",1))==alice)
assert(leaderboardPlayerFromLabel(label("Row","unrelated"))==nil)
names[bob]="Rogue One";assert(leaderboardPlayerFromLabel(label("Row","Rogue One"))==nil)
''')


    def test_local_client_presence_is_independent_of_queues_and_rejects_stale_or_other_servers(self):
        service=self.part('      tbl358.localClients=function()', '      tbl358.channel = function(')
        self.run_luau(r'''
local now=100;local os={time=function() return now end,clock=function() return now end}
local function clone(t) local r={};for k,v in t do r[k]=v end;return r end
local disk={};local reads=0;local writes=0
local readJson=function(path) reads+=1;return disk[path] and clone(disk[path]) end
local writeJson=function(path,value) writes+=1;disk[path]=clone(value);return true end
local alice={UserId=1};local bob={UserId=2};local foreign={UserId=3};local inactive={UserId=4}
local players={alice,bob,foreign,inactive}
local function create(player,job,place)
 local tbl358={};local LocalPlayer23=player;local game={JobId=job,PlaceId=place}
 local getResult25={GetPlayers=function() return players end}
 local v1317={Heartbeat={Connect=function(_,fn) return {Disconnect=function(self) self.disconnected=true end,fire=fn} end}}
'''+service+r'''
 return tbl358.localClients()
end
local a=create(alice,"same",10);local b=create(bob,"same",10);create(foreign,"other",10)
a.tick();assert(a.isAlly(bob) and b.isAlly(alice),"idle loaded clients must be recognized without a worker/queue")
assert(not a.isAlly(foreign) and not a.isAlly(inactive))
local count=reads;for i=1,1000 do assert(a.isAlly(bob)) end;assert(reads==count,"hot proximity checks must use the cached presence")
local filename="sentinel/.cache/blade_local_clients/p_2.json"
disk[filename].placeId=11;a.tick();assert(not a.isAlly(bob))
disk[filename].placeId=10;disk[filename].at=now+20;a.tick();assert(not a.isAlly(bob),"future records cannot mark enemies as local")
b.tick();a.tick();assert(a.isAlly(bob))
now+=9;assert(not a.isAlly(bob),"crashed accounts expire even if active=true was left on disk")
b.tick();a.tick();assert(a.isAlly(bob))
b.stop();a.tick();assert(not a.isAlly(bob) and not b.isAlly(alice))
local w=writes;b.stop();assert(writes==w,"unload cleanup is idempotent")
players={alice};a.tick();assert(next(a.members)==1 and a.checked[2]==nil)
''')

    def test_menu_masks_coalesce_events_cap_frame_work_and_release_destroyed_ui(self):
        masks=self.part('        local menuMasks={', '        a11260.Maid:Give(v2420.Heartbeat:Connect(function()')
        queue=self.part('local function __frameWorkQueue()', 'local __UI_FILES = {')
        self.run_luau(r'''
local task={wait=function() end};local flag135=true;local Toggles16={StreamerMode={Value=true}}
local function signal()
 local handlers={};local s={}
 s.Connect=function(_,fn) local key={};handlers[key]=fn;return {Disconnect=function() handlers[key]=nil end} end
 s.fire=function() local copy=table.clone(handlers);for key,fn in copy do if handlers[key] then fn() end end end
 s.count=function() local n=0;for _ in handlers do n+=1 end;return n end
 return s
end
local function object()
 local changed=signal();local destroyed=signal();local added=signal();local value="Original";local writes=0
 local result={Parent=true,Destroying=destroyed,DescendantAdded=added,GetPropertyChangedSignal=function() return changed end,GetChildren=function() return {} end}
 setmetatable(result,{__index=function(_,key) if key=="Text" then return value elseif key=="writes" then return writes end end,__newindex=function(t,key,v) if key=="Text" then writes+=1;value=v;changed.fire() else rawset(t,key,v) end end})
 return result,changed,destroyed
end
'''+queue+masks+r'''
local label,changed,destroyed=object()
menuMasks.bind(label,"Text",function() return "Alias" end)
for i=1,1000 do menuMasks.bind(label,"Text",function() return "Alias" end);changed.fire() end
assert(changed.count()==1 and destroyed.count()==1 and label.writes==0,"binding/changing must queue, never recursively rewrite")
menuMasks.flush();assert(label.Text=="Alias" and label.writes==1 and next(menuMasks.pending)==nil)
-- Simulate Roblox enforcing the original text from its own callback.
local enforce=changed:Connect(function() if label.Text~="Original" then label.Text="Original" end end)
changed.fire();local before=label.writes;menuMasks.flush();assert(label.writes-before==2,"one bounded attempt, not an event feedback loop")
enforce:Disconnect();destroyed.fire();assert(changed.count()==0 and destroyed.count()==0 and menuMasks.entries[label]==nil and menuMasks.pending[label]==nil)
for i=1,500 do
 local item,_,death=object();menuMasks.bind(item,"Text",function() return "x" end);menuMasks.watchRoot(item,function() end);death.fire()
end
assert(next(menuMasks.entries)==nil and next(menuMasks.roots)==nil,"destroyed menus cannot accumulate listeners")
local labels={}
for i=1,100 do local item=object();table.insert(labels,item);menuMasks.bind(item,"Text",function() return "Alias" end) end
menuMasks.flush();local updates=0;for _,item in labels do updates+=item.writes end
assert(updates>0 and updates<=32,"one frame must have bounded work")
menuMasks.clear();assert(next(menuMasks.entries)==nil and next(menuMasks.pending)==nil)
for _,item in labels do assert(item.Text=="Original") end
''')


    def test_charge_reports_success_before_release_decay_and_yields_to_blade_owner(self):
        charge=self.part('          local chargeUntil = function(a1624, a2192)', '          a1593.State.mana = {')
        self.run_luau(r'''
local clock=0;local tick=function() return clock end
local mana={Value=0};local charging=false;local charges=0;local releases=0
local character={FindFirstChildWhichIsA=function() return nil end,FindFirstChild=function(_,key) if key=="Mana" then return mana elseif key=="Charge" then return charging end end}
local LocalPlayer15={Character=character};local a1593={State={}};local canUse=function() return true end
local Toggles7={};local tbl220={false};local flag40=false
local decharge=function() releases+=1;charging=false;mana.Value-=0.7 end
local fn438=function(seconds) clock+=seconds end
local charge=function() charges+=1;charging=true;mana.Value=math.min(95,mana.Value+20);clock+=0.1 end
'''+charge+r'''
assert(chargeUntil(95,function() return true end)==true)
assert(mana.Value<94.9 and releases==1,"success must survive decharge and its delay")
a1593.State.bladeManaOwner=true;mana.Value=0;local before=charges
assert(chargeUntil(95)==false and charges==before,"background calls must yield to Blade")
assert(chargeUntil(95,function() return true end)==true and charges>before,"owned Blade charge is allowed")
a1593.State.bladeManaOwner=false;mana.Value=0
charge=function() charges+=1;charging=true;mana.Value=10;a1593.State.bladeManaOwner=true end
before=charges;assert(chargeUntil(95)==false and charges==before+1,"an already-running background charge must exit on ownership")
''')

    def test_mana_punch_releases_charge_before_four_hits_even_after_mana_decays(self):
        punch=self.part('__L3.bladeManaPunch=function', '__L3.bladeXPShriekers=function')
        self.run_luau(r'''
local clock=0;local os={clock=function() return clock end};local __L3={bladeStatus=function() end}
local mana={Value=10};local tool=true;local charging=false;local releaseAt;local cooldown=0;local attacks=0;local charges=0
local hum={UnequipTools=function() tool=false end}
local character={FindFirstChildOfClass=function() return hum end,FindFirstChildWhichIsA=function() return tool end,FindFirstChild=function(_,key) if key=="Mana" then return mana elseif key=="Charge" then return charging end end}
local LocalPlayer21={Character=character};local a1723={State={}}
local fn576=function() return clock<cooldown end
local task={wait=function(seconds) clock+=math.max(0.05,math.ceil((seconds or 0)/0.05)*0.05);if releaseAt and clock>=releaseAt then charging=false;releaseAt=nil end end}
a1723.State.mana={chargeUntil=function(target,active)
 assert(target==95 and active() and a1723.State.bladeManaOwner);charges+=1
 charging=true;mana.Value=94.3;return true -- The real controller reached 95 before releasing/returning.
end,decharge=function() if charging and not releaseAt then releaseAt=clock+0.15 end end}
local fn577=function() assert(not charging and not tool and not fn576() and a1723.State.bladeManaOwner);attacks+=1;cooldown=clock+0.35;mana.Value-=10 end
'''+punch+r'''
assert(__L3.bladeManaPunch(function() return true end) and attacks==4 and charges==1)
assert(not a1723.State.bladeManaOwner)
mana.Value=10;a1723.State.mana.chargeUntil=function() mana.Value=60;return false end
assert(not __L3.bladeManaPunch(function() return true end) and attacks==4 and not a1723.State.bladeManaOwner)
a1723.State.mana.chargeUntil=function() error("charge failed") end
assert(not __L3.bladeManaPunch(function() return true end) and not a1723.State.bladeManaOwner)
''')

    def test_decharge_releases_held_key_even_after_remote_becomes_available(self):
        decharge=self.part('          local decharge = function()', '          local canUse = function()')
        self.run_luau(r'''
local keyHeld=true;local releases=0;local fired=0;local v739="boolean"
local fn436=function() if keyHeld then keyHeld=false;releases+=1 end end
local v738={FireServer=function(_,value) assert(value==false);fired+=1 end}
'''+decharge+r'''
decharge();assert(not keyHeld and releases==1 and fired==1)
decharge();assert(releases==1 and fired==2)
''')


    def test_rot_counts_only_tracked_jail_after_carry_release_and_settles_once(self):
        counter=self.part('        local rotQueueOnCount\n', '        local Maid9 = a1849.Maid')
        ledger=self.part('        rotDelivery.closeDialogue=function(', '        local fn703 = function(')
        self.run_luau('local FResult3={inDialogue=function() return false end,requestClose=function() end}\n'+r'''
local clock=0;local os={clock=function() return clock end};local active=true;local carrying=true;local jail=false
local task={wait=function(t) clock+=t end}
local v1346=0;local saved;local updated=0;local fn692=function() end
local qResult4={set=function(key,value) assert(key=="rotbot_count");saved=value end}
local victim={};local other={};local rotCarriedCharacter=victim
local v1345={HasTag=function(_,character,tag) return character==victim and jail end}
local rotWalkStatus={SetText=function() end};local fn697=function() return active end;local fn699=function() return carrying end
local onWait=function() end;local task={wait=function(dt) clock+=dt;onWait() end}
'''+counter+ledger+r'''
rotQueueOnCount=function() updated+=1 end
local tx=rotDelivery.begin(victim);assert(tx and rotDelivery.begin(other)==nil)
-- A dialogue success and a dropped carry alone are not evidence of prison.
carrying=false;assert(not rotDelivery.await(tx) and v1346==0 and saved==nil)
carrying=true;rotCarriedCharacter=victim;tx=rotDelivery.begin(victim)
local start=clock
onWait=function()
 if clock-start>=2 then tx.jailed=true end -- Jailed event can be transient before rejoin.
 if clock-start>=2.4 then carrying=false end
end
assert(rotDelivery.await(tx) and v1346==1 and saved==1 and updated==1 and clock-start>=2.5)
assert(not rotDelivery.await(tx) and not fn693(victim) and v1346==1,"dialogue replay and duplicate tag cannot count twice")
assert(rotDelivery.begin(victim)==nil)
rotCarriedCharacter=other;carrying=true;local tx2=rotDelivery.begin(other);active=false
assert(not rotDelivery.await(tx2) and v1346==1,"Stop must not presume pending delivery")
assert(rotDelivery.pending==tx2,"menu pause must keep pending delivery evidence")
active=true;carrying=false;tx2.jailed=true;onWait=function() end
assert(rotDelivery.await(tx2) and v1346==2,"confirmed pending delivery is counted once on resume")
''')

    def test_rot_jail_event_does_not_count_master_or_unrelated_players(self):
        counter=self.part('        local rotQueueOnCount\n', '        local Maid9 = a1849.Maid')
        event=self.part('        Maid9:Give(v1345:GetInstanceAddedSignal("Jailed")', '        local fn694 = function()')
        latch=self.part('        rotSupplier.jailBlocked=function(', '        rotSupplier.recoverJail=function()')
        self.run_luau(r'''
local v1346=0;local qResult4={set=function() end};local fn692=function() end
local clock=0;local os={clock=function() return clock end};local rotSupplier={}
local callback;local localCharacter={};local victim={};local stranger={};local LocalPlayer24={}
local getResult26={GetPlayerFromCharacter=function(_,c) return c==localCharacter and LocalPlayer24 or {} end}
local tbl365={true};local carrier=true;local fn670=function() return carrier end
local v1345={GetInstanceAddedSignal=function() return {Connect=function(_,fn) callback=fn;return {} end} end}
local Maid9={Give=function() end}
'''+latch+counter+event+r'''
rotDelivery.pending={character=victim}
callback(stranger);assert(v1346==0 and not rotDelivery.pending.jailed)
callback(victim);assert(v1346==0 and rotDelivery.pending.jailed,"receiver event only marks its tracked transaction")
callback(localCharacter);assert(v1346==0,"receiver being jailed is not a successful delivery")
carrier=false;callback(stranger);assert(v1346==0,"a supplier cannot count someone else's jail")
clock=3;callback(localCharacter);clock=4;callback(localCharacter);assert(v1346==1,"supplier own tag counts once")
assert(rotSupplier.jailCharacter==localCharacter,"supplier jail event is latched independently of later tag removal")
assert(rotSupplier.jailAt==3,"duplicate jail events must not restart the delay")
''')

    def test_rot_queue_resumes_stage_count_after_menu_without_using_lifetime_total(self):
        join=self.part('        local function queueJoin()', '        local function queueLeave(')
        oncount=self.part('        rotQueueOnCount=function()', '        -- Blade/Sigil P2')
        self.run_luau(r'''
local rotSupplier={};local rotQueueEntry;local savedStage=7;local runId="run-1";local persisted
local a1849={State={bladeRotProgress=function() return savedStage,runId end,onRotDeliveryConfirmed=function(n) savedStage=n end}}
local previous={state="left",jobId="same",runId="run-1",progress=7,joined=10}
local MResult={available=function() return true end,readJson=function() return previous end}
local fn670=function() return true end;local fn672=function() error("unexpected queue error") end
local Library9={Toggles={BlatantMode={Value=true}}};local LocalPlayer24={UserId=1,Name="Receiver"}
local game={JobId="same"};local rotQueuePath="queue.json";local v1346=40
local DateTime={now=function() return {UnixTimestampMillis=100} end};local os={time=function() return 100 end,clock=function() return 100 end}
local queueWrite=function(entry) persisted=table.clone(entry);return true end
local qResult4={set=function() end,remove=function() end};local rotQueueQuietSince=0;local fn692=function() end
local rotQueueOwnerId=1;local rotQueueOnCount
'''+join+oncount+r'''
assert(queueJoin() and rotQueueEntry.progress==7 and rotQueueEntry.baseline==33)
v1346+=1;rotQueueOnCount();assert(rotQueueEntry.progress==8 and savedStage==8 and persisted.progress==8)
previous=table.clone(rotQueueEntry);previous.state="left";rotQueueEntry=nil
assert(queueJoin() and rotQueueEntry.progress==8 and rotQueueEntry.baseline==33,"manual menu resumes 8/16, not zero or lifetime 41")
rotQueueEntry=nil;savedStage=nil;runId="run-2"
assert(queueJoin() and rotQueueEntry.progress==0 and rotQueueEntry.baseline==41,"new runs cannot inherit a previous run's count")
rotQueueEntry=nil;runId="run-1";previous.jobId="other"
assert(queueJoin() and rotQueueEntry.progress==0,"foreign server queue records cannot restore this count")
''')


    def test_blade_core_yields_when_stage_returns_immediately(self):
        loop=self.part('          while tbl303[1] do\n            local phase = tbl308[1].phase', '        __L3.vector318 =')
        loop=loop.rsplit('\n        end',1)[0]
        self.run_luau(r'''
local tbl303={true};local tbl308={{phase="B1_SWORD"}};local attempts=0;local waits=0;local seconds=0
local __L3={bladeEnabled=function() return true end,bladeStep=function(phase) assert(phase=="B1_SWORD");attempts+=1 end}
local task={wait=function(dt) assert(dt>=0.1);waits+=1;seconds+=dt;if waits>=200 then tbl303[1]=false end end}
'''+loop+r'''
assert(attempts==200 and waits==200 and seconds>=19.99,"an immediate retry must yield rather than spin until crash")
''')

    def test_wrap_inspection_cache_expires_is_bounded_and_does_not_retain_captures(self):
        helper=self.part('          local wrapChecks=setmetatable', '          local v140\n')
        self.run_luau(r'''
local clock=0;local os={clock=function() return clock end};local RunService={};local reads=0;local captured={}
local uiRoot={};local packages={};local game={GetService=function() return uiRoot end,FindFirstChild=function() return packages end}
local scriptFor={};local getfenv=function(fn) return {script=scriptFor[fn]} end
local typeof=function(value) return type(value)=="table" and value.instance and "Instance" or type(value) end
local getupvalues=function(fn) reads+=1;return captured[fn] or {} end
'''+helper+r'''
local target=function() end;captured[target]={RunService};assert(wrappedRunServiceOnly(target))
for i=1,1000 do assert(wrappedRunServiceOnly(target)) end;assert(reads==1)
captured[target]={RunService,{large="graph"}};clock=1.1
assert(not wrappedRunServiceOnly(target) and reads==2,"cache must re-evaluate mutable captures")
for i=1,2000 do local fn=function() return i end;captured[fn]={{large="graph"}};assert(not wrappedRunServiceOnly(fn)) end
assert(wrapCheckCount<=512)
for _,entry in wrapChecks do
 assert(type(entry.at)=="number" and type(entry.blocked)=="boolean")
 local n=0;for _ in entry do n+=1 end;assert(n==2,"cache must retain decisions only")
end
local ui=function() end
scriptFor[ui]={instance=true,IsA=function() return false end,IsDescendantOf=function(_,root) return root==uiRoot end}
local before=reads;assert(engineUI(ui) and reads==before,"Roblox UI must bypass expensive capture inspection")
scriptFor[ui]={instance=true,IsA=function(_,class) return class=="CoreScript" end}
assert(engineUI(ui))
scriptFor[ui]={instance=true,IsA=function() return false end,IsDescendantOf=function(_,root) return root==packages end}
assert(engineUI(ui),"CorePackages UI modules must bypass capture inspection too")
scriptFor[ui]=nil;assert(not engineUI(ui))
''')


    def test_ui_queue_is_fair_bounded_reentrant_and_discards_destroyed_work(self):
        queue=self.part('local function __frameWorkQueue()', 'local __UI_FILES = {')
        self.run_luau(r"""
local clock=0;local os={clock=function() return clock end}
"""+queue+r"""
local q=__frameWorkQueue();local order={}
local hot
hot=function() table.insert(order,"hot");q.push("hot",hot);q.step() end
q.push("hot",hot)
for i=1,100 do q.push(i,function() table.insert(order,i) end) end
q.step();assert(#order==32 and order[1]=="hot" and order[32]==31)
q.step();q.step();q.step()
assert(order[101]==100 and order[102]=="hot","hot properties cannot starve quiet rows")
q.clear();local calls=0
for i=1,1000 do q.push("same",function() calls+=1 end) end
q.step();assert(calls==1 and next(q.entries)==nil)
-- Removing the old tail must not allow newly enqueued work to run in this same frame.
q.push("first",function() q.remove("last");q.push("new",function() calls+=100 end) end)
q.push("last",function() error("removed") end)
q.step();assert(calls==1 and q.entries.new)
q.step();assert(calls==101)
for i=1,1000 do q.push(i,function() error("destroyed work") end);q.remove(i) end
assert(q.head==nil and q.tail==nil and next(q.entries)==nil)
-- File/UI callbacks that yield must not permit a second Heartbeat to enter the same queue.
q.push("slow",function() coroutine.yield();calls+=1 end)
local co=coroutine.create(q.step);assert(coroutine.resume(co));assert(q.busy)
q.push("next",function() calls+=1 end);q.step();assert(calls==101)
assert(coroutine.resume(co));assert(not q.busy and calls==102)
q.step();assert(calls==103)
q.push("bad",function() error("UI replaced while applying") end);q.step();assert(not q.busy)
-- Time limit counts application time, not just the number of entries.
for i=1,10 do q.push(i,function() clock+=0.003;calls+=1 end) end
q.step();assert(calls==104)
q.close();q.push("closed",function() calls+=1 end);q.step();assert(calls==104 and next(q.entries)==nil)
""")

    def test_deferred_text_events_and_stat_names_do_not_chain_writes(self):
        queue=self.part('local function __frameWorkQueue()', 'local __UI_FILES = {')
        masks=self.part('        local menuMasks={', '        a11260.Maid:Give(v2420.Heartbeat:Connect(function()')
        stat=self.part('        local fn1143 = function(a11295)', '        local fn1145 = function()')
        self.run_luau(r"""
local clock=0;local os={clock=function() return clock end};local deferred={};local useDeferred=true
local function signal()
 local listeners={};local s={}
 s.Connect=function(_,fn)
  local key={};listeners[key]=fn;return {Disconnect=function() listeners[key]=nil end}
 end
 s.fire=function()
  for key,fn in table.clone(listeners) do
   if useDeferred then table.insert(deferred,function() if listeners[key] then fn() end end)
   elseif listeners[key] then fn() end
  end
 end
 s.count=function() local n=0;for _ in listeners do n+=1 end;return n end
 return s
end
local function drain()
 local passes=0
 while #deferred>0 do
  passes+=1;assert(passes<10,"property events recursively wrote more Text")
  local batch=deferred;deferred={};for _,run in batch do run() end
 end
end
local function label(initial)
 local changed,death,added=signal(),signal(),signal();local text=initial;local writes=0
 local obj={Parent=true,Destroying=death,DescendantAdded=added,GetChildren=function() return {} end,
  IsA=function(_,name) return name=="TextLabel" end,GetPropertyChangedSignal=function() return changed end}
 setmetatable(obj,{__index=function(_,k) if k=="Text" then return text elseif k=="writes" then return writes end end,
  __newindex=function(t,k,v) if k=="Text" then text=v;writes+=1;changed.fire() else rawset(t,k,v) end end})
 return obj,changed,death
end
local flag135=true;local Toggles16={StreamerMode={Value=true}}
local task={wait=function() end}
local fn1137=function(text) return text=="RealUser" end
local fn1123=function() return "Alias" end
"""+queue+masks+stat+r"""
local mine,changed,death=label("RealUser");fn1143(mine)
local other=label("SomeoneElse");fn1143(other)
menuMasks.flush();drain();assert(mine.Text=="Alias" and mine.writes==1 and other.writes==0)
menuMasks.flush();drain();assert(mine.writes==1,"our deferred event must not rewrite unchanged text")
local enforce=changed:Connect(function() if mine.Text~="RealUser" then mine.Text="RealUser" end end)
mine.Text="RealUser";drain()
for i=1,200 do
 local before=mine.writes;menuMasks.flush();drain()
 assert(mine.writes-before==2,"exactly one mask attempt and one engine rewrite per frame")
end
enforce:Disconnect()
local before=mine.writes
mine.Text="RealUser";death.fire();drain();menuMasks.flush()
assert(mine.writes==before+1 and menuMasks.entries[mine]==nil and changed.count()==0)
-- Turning off the feature while a read yields cannot write an obsolete alias later.
local slow=label("RealUser")
menuMasks.bind(slow,"Text",function() coroutine.yield();return "Alias" end)
local worker=coroutine.create(menuMasks.flush);assert(coroutine.resume(worker))
menuMasks.clear();assert(coroutine.resume(worker));assert(slow.Text=="RealUser")
assert(next(menuMasks.pending)==nil and next(menuMasks.entries)==nil)
""")

    def test_esc_reopen_reuses_one_worker_and_does_not_wait_for_rendering(self):
        scan=self.part('        local fn1142 = function()', '        local fn1143 = function(')
        self.run_luau(r"""
local flag134=false;local flag135=false;local Toggles16={StreamerMode={Value=true}}
local scheduled={};local starts=0;local scans=0
local task={wait=function() coroutine.yield() end,spawn=function(fn)
 starts+=1;local co=coroutine.create(fn);table.insert(scheduled,co);assert(coroutine.resume(co))
end}
local v2420={RenderStepped={Wait=function() error("rendering is disabled in background") end}}
local root={FindFirstChild=function(self) return self end};local v2426=root
local fn1136=function() return root end
local fn1138=function() scans+=1 end;local fn1139=function() end;local fn1140=function() end;local fn1141=function() end
"""+scan+r"""
fn1142();assert(starts==1 and flag134 and flag135)
for i=1,200 do
 flag135=false -- MenuClosed
 fn1142() -- reopen before the old worker's next scheduled tick
 assert(starts==1 and flag135)
 assert(coroutine.resume(scheduled[1]))
end
assert(scans==200)
flag135=false;assert(coroutine.resume(scheduled[1]));assert(not flag134)
fn1142();assert(starts==2)
Toggles16.StreamerMode.Value=false;assert(coroutine.resume(scheduled[2]));assert(not flag134)
""")

    def test_scramble_leaderboard_paints_outside_text_callbacks_and_cleans_up(self):
        queue=self.part('local function __frameWorkQueue()', 'local __UI_FILES = {')
        painters=self.part('        local tbl549 = {}', '        a11194.State.leaderboardLabelFor = function(')
        self.run_luau(r"""
local clock=0;local os={clock=function() return clock end};local heart;local cleanup={}
local v2233={Heartbeat={Connect=function(_,fn) heart=fn;return {} end}}
local active=true;local LocalPlayer32={};local flag119=false
local a11194={Maid={Give=function(_,v) table.insert(cleanup,v) end},State={
 scrambleOn=function() return active end,maskUser=function() return "AliasUser" end,
 maskRogue=function() return "AliasCharacter" end}}
local fn1036=function() return "RealCharacter" end
local function signal()
 local list={};local s={Connect=function(_,fn) local key={};list[key]=fn;return {Disconnect=function() list[key]=nil end} end}
 s.fire=function() for key,fn in table.clone(list) do if list[key] then fn() end end end
 s.count=function() local n=0;for _ in list do n+=1 end;return n end
 return s
end
local changed,death=signal(),signal();local text="RealCharacter";local writes=0
local label={Parent=true,MouseEnter=signal(),MouseLeave=signal(),Destroying=death,GetPropertyChangedSignal=function() return changed end}
setmetatable(label,{__index=function() return text end,__newindex=function(_,k,v) assert(k=="Text");text=v;writes+=1;changed.fire() end})
"""+queue+painters+r"""
fn1059({},label);assert(writes==0);heart();assert(text=="AliasCharacter")
label.MouseEnter.fire();heart();assert(text=="AliasUser")
label.MouseLeave.fire();heart();assert(text=="AliasCharacter")
local enforce=changed:Connect(function() if text~="RealCharacter" then label.Text="RealCharacter" end end)
label.Text="RealCharacter"
for i=1,100 do local n=writes;heart();assert(writes-n<=2) end
enforce:Disconnect();death.fire();heart()
assert(changed.count()==0 and label.MouseEnter.count()==0 and tbl549[label]==nil and next(leaderboardPaint.entries)==nil)
""")

    def test_coroutine_inspection_uses_scalar_reads_and_survives_executor_reentry(self):
        core=self.part('local fn44 = function()', '    tbl44.f = function()')
        self.run_luau(r"""
local clock=0;local os={clock=function() return clock end};local __bootSession={};local tbl44={};local hooks={}
local fire=function() end;local destroy=function() end;local workspace={Destroy=destroy}
local Instance={new=function() return {FireServer=fire} end};local RunService={}
local services={Players={LocalPlayer={CharacterAdded={Connect=function() return {Disconnect=function() end} end}}},RunService=RunService}
tbl44.a=function() return services end;tbl44.e=function() return {keyHandlerEnabled=function() return false end} end
local getgenv=function() return {} end;local checkcaller=function() return false end
local newcclosure=function(fn) return fn end;local islclosure=function() return true end
local hookfunction=function(target,replacement) local old=hooks[target] or target;hooks[target]=replacement;return old end
local task={spawn=function(fn) fn() end,wait=function() end}
local captured={};local sizes={};local infoReads=0;local scalarReads=0;local bulkReads=0;local reenter=false;local throw=false
local getupvalues=function(fn) bulkReads+=1;return captured[fn] or {} end
local debug={info=function() return "caller" end,getinfo=function(fn)
 infoReads+=1
 if reenter then local nested=hooks[coroutine.wrap](function() return "nested" end);assert(nested()=="nested") end
 if throw then error("executor unavailable") end
 return {nups=sizes[fn] or 0}
end,getupvalue=function(fn,index) scalarReads+=1;return captured[fn][index] end}
local game={GetService=function() return {} end,FindFirstChild=function() return {} end}
local getfenv=function() return {} end
"""+core+r"""
fn44()("Normal")
local target=function() return "blocked body" end;captured[target]={RunService};sizes[target]=1
assert(hooks[coroutine.wrap](target)()==nil)
for i=1,1000 do assert(hooks[coroutine.wrap](target)()==nil) end
assert(infoReads==1 and scalarReads==1 and bulkReads==0)
local ordinary=function() return "ordinary" end;sizes[ordinary]=10000
assert(hooks[coroutine.wrap](ordinary)()=="ordinary" and scalarReads==1 and bulkReads==0)
clock=2;captured[target]={{}};assert(hooks[coroutine.wrap](target)()=="blocked body")
clock=4;reenter=true;assert(hooks[coroutine.wrap](ordinary)()=="ordinary");reenter=false
clock=6;throw=true;assert(hooks[coroutine.wrap](ordinary)()=="ordinary" and bulkReads==1)
throw=false;clock=8;assert(hooks[coroutine.wrap](ordinary)()=="ordinary","inspection failure cannot leave the reentry lock stuck")
__bootSession.coreCleanup();assert(hooks[coroutine.wrap]==coroutine.wrap)
""")

    def test_legacy_progression_stages_yield_on_immediate_failure_too(self):
        loop=self.part('          while tbl303[1] do\n            local phase = tbl308[1].phase', '        __L3.vector318 =')
        loop=loop[:loop.rfind('        end')]
        self.run_luau(r"""
local tbl303={true};local tbl308={{phase="P6"}};local calls=0;local waits=0
local __L3={bladeEnabled=function() return true end,fn633=function() calls+=1 end}
local task={wait=function(dt) assert(dt==0.1);waits+=1;if waits==100 then tbl303[1]=false end end}
"""+loop+r"""
assert(waits==100 and calls==100)
""")

    def test_leaderboard_scan_is_single_flight_budgeted_and_cancellable(self):
        scan=self.part('        local fn1067 = function()', '        local fn1068 = function()')
        guard=self.part('        local flag124 = false', '        local fn1071 = function()')
        self.run_luau(r"""
local scans=0;local inspected=0;local waits=0;local scheduled={};local flag119=false;local stop=false
local task={wait=function()
 waits+=1;if stop then flag119=true end
 coroutine.yield()
end,spawn=function(fn) local co=coroutine.create(fn);table.insert(scheduled,co);assert(coroutine.resume(co)) end}
local gui={Parent=true,WaitForChild=function(self) return self end}
local LocalPlayer32={FindFirstChildOfClass=function() return gui end}
local getreg_=function() scans+=1;local t={};for i=1,2000 do t[i]=function() return i end end;return t end
local v2238=function() return {} end;local v2242=function() end
local getfenv_=function() inspected+=1;return {} end;local v2239=function() return true end
local v2241=function() return {} end;local v2240
local collectgarbage=function() error("must not force a full heap collection for leaderboard lookup") end
"""+scan+guard+r"""
fn1070();for i=1,100 do fn1070() end;assert(#scheduled==1 and flag124)
local co=scheduled[1]
while coroutine.status(co)~="dead" do
 local before=inspected;assert(coroutine.resume(co));assert(inspected-before<=64,"scan must yield between bounded batches")
end
assert(scans==1 and inspected==2000 and waits>20 and not flag124)
stop=true;fn1070();local cancelled=scheduled[2]
while coroutine.status(cancelled)~="dead" do assert(coroutine.resume(cancelled)) end
assert(not flag124 and inspected==2000,"unload stops the scan before inspecting more closures")
""")
        startup=self.part('        local fn1071 = function()', '        a11194.Maid:Give(function()\n          flag119 = true')
        self.assertNotIn('pcall(fn1067)',startup)

    def test_presence_refresh_does_not_stack_when_executor_file_write_yields(self):
        service=self.part('      tbl358.localClients=function()', '      tbl358.channel = function(')
        self.run_luau(r"""
local tbl358={};local LocalPlayer23={UserId=1};local game={JobId="job",PlaceId=1}
local getResult25={GetPlayers=function() return {LocalPlayer23} end};local pending=false;local writes=0;local fail=false
local v1317={Heartbeat={Connect=function(_,fn) return {fire=fn,Disconnect=function() end} end}}
local readJson=function() return nil end
local writeJson=function() writes+=1;if pending then coroutine.yield() end;if fail then error("disk error") end;return true end
"""+service+r"""
local clients=tbl358.localClients();assert(writes==1)
pending=true;local co=coroutine.create(clients.tick);assert(coroutine.resume(co))
assert(clients.busy)
for i=1,200 do clients.connection.fire(1) end
assert(writes==2,"only one executor write may remain in flight")
pending=false;assert(coroutine.resume(co));assert(not clients.busy)
fail=true;assert(not pcall(clients.tick));assert(not clients.busy)
fail=false;clients.tick();assert(writes==4)
""")

    def test_blade_autosave_has_one_inflight_write_and_recovers_after_error(self):
        save=self.part('        bladePrefs.save=function()', '        bladePrefs.restore=function()')
        self.run_luau(r"""
local bladePrefs={ready=true,file="settings",snapshot=function() return {} end}
local a11542={State={}};local version=1;local writes=0;local pause=true;local fail=false
local game={GetService=function() return {JSONEncode=function() return tostring(version) end} end}
local writefile=function() writes+=1;if pause then coroutine.yield() end;if fail then error("disk") end end
local warn=function() end
local SaveManager={WriteConfig=function(_,path,text)
 local ok,err=pcall(writefile,path,text);return ok,err
end}
"""+save+r"""
local co=coroutine.create(bladePrefs.save);assert(coroutine.resume(co));assert(bladePrefs.saving)
for i=1,200 do bladePrefs.save() end;assert(writes==1)
pause=false;assert(coroutine.resume(co));assert(not bladePrefs.saving and bladePrefs.last=="1")
version=2;fail=true;assert(not bladePrefs.save() and not bladePrefs.saving and bladePrefs.last=="1")
fail=false;assert(bladePrefs.save() and bladePrefs.last=="2")
bladePrefs.save();assert(writes==3,"unchanged settings should not be rewritten")
""")

    def test_own_leaderboard_alias_is_idempotent_and_preserves_hover_name_changes(self):
        binding=self.part('                menuMasks.bind(v2585,"Text",function()', '                local fn1260=')
        self.run_luau(r"""
local alias="RealUser 100%";local LocalPlayer33={Name="RealUser",DisplayName="Real Display"}
local v2585={Text="@RealUser [rank]"};local fn1123=function() return alias end
local reader;local menuMasks={entries={[v2585]={}},bind=function(_,_,read) reader=read end}
"""+binding+r"""
local function flush() local value=reader();if value then v2585.Text=value end end
for i=1,1000 do flush() end
assert(v2585.Text=="@RealUser 100% [rank]","alias containing username cannot grow on every change event")
alias="Next";flush();assert(v2585.Text=="@Next [rank]","changing alias updates the last rendered name")
v2585.Text=alias;flush();alias="Third";flush();assert(v2585.Text=="Third","hovered name must follow alias changes too")
v2585.Text="Real Display";flush();assert(v2585.Text=="Third")
v2585.Text="Character Name";flush();assert(v2585.Text=="Character Name","unrelated character text stays unchanged")
""")


    def test_rot_pickup_prioritizes_nearest_eligible_alt_without_p14_detour(self):
        collect=self.part('        local function rotCollectSelected()', '        local rotWalkElapsed =')
        self.run_luau(VEC+r"""
local clock=10;local os={clock=function() return clock end};local active=true;local carrying=false
local fn697=function() return active end;local fn699=function() return carrying end
local rotDelivery={closeDialogue=function() return true end,counted={},await=function() error("no pending transaction") end}
local rotPickupRetry=setmetatable({}, {__mode="k"});local players={};local names={}
local function add(name,id,distance,opts)
 opts=opts or {};local tags={Unconscious=opts.down~=false,Jailed=opts.jailed}
 local character={tags=tags,FindFirstChild=function(_,key) if key=="Carried" then return opts.carried end end}
 local p={Name=name,UserId=id,Character=character,Parent=true,distance=distance}
 players[name]=p;table.insert(names,name);return p
end
local far=add("Far",1,30);local jailed=add("Jailed",2,1,{jailed=true})
local near=add("Near",3,3);local carried=add("Carried",4,1,{carried={IsA=function() return false end}})
local asleep=add("Awake",5,1,{down=false});local counted=add("Counted",6,1,{jailed=true})
local queued=add("Receiver",7,1);rotDelivery.counted[counted.Character]=true
local queueRoster=function() return {{userId=7}} end
local fn698=function() return names end
local rotTargetDown=function(c) return c and c.tags.Unconscious end
local v1345={HasTag=function(_,c,tag) return c.tags[tag] end}
local MResult={playerByName=function(name) return players[name] end,distanceTo=function(p) return p.distance end,
 rootOf=function(p) return {Position=Vector3.new(p.distance,0,0)} end}
local a1849={State={bladeRunAlts={},bladeReceiverAtP14=true}}
local rotSupplier={receiverPoint=Vector3.new(0,0,0)};local sResult10={root=function() return {Position=Vector3.new(10,0,0)} end}
local picked={};local delivered={};local walks=0;local failPickup=false
local fn702=function(p) table.insert(picked,p.Name);carrying=not failPickup;return not failPickup end
local fn703=function(name) table.insert(delivered,name);carrying=false end
local rotWalkStatus={SetText=function() end}
local rotWalkTo=function(destination,allowed)
 walks+=1;assert(allowed());local position=destination()
 for _,p in players do if position.X==p.distance then p.distance=3 end end
 return true
end
"""+collect+r"""
rotCollectSelected();assert(picked[1]=="Near" and delivered[1]=="Near" and walks==0,"near downed alt takes priority over return to P14")
-- A failed nearest pickup yields the next attempt to another ready target.
failPickup=true;rotCollectSelected();assert(rotPickupRetry[near.Character]==10.5)
failPickup=false;rotCollectSelected();assert(delivered[2]=="Far" and walks==1)
-- With no ready victim, return to P14 so suppliers can see the receiver again.
for _,p in players do p.Character.tags.Unconscious=false end
rotCollectSelected();assert(walks==2)
""")

    def test_rot_carry_polls_confirmation_quickly_without_spamming_remote(self):
        pickup=self.part('        local fn702 = function(', '        local rotWalkStatus =')
        self.run_luau(r"""
local clock=0;local os={clock=function() return clock end};local active=true;local grabbing=false;local sent={}
local character={tags={Unconscious=true},FindFirstChild=function() end};local player={Parent=true,Character=character}
local rotDelivery={snapshotCarried=function() return {} end,identify=function() return character end,begin=function() return {} end};local rotCarriedCharacter;local fn697=function() return active end;local fn699=function() return grabbing end
local v1345={HasTag=function(_,c,tag) return c.tags[tag] end};local distance=3
local MResult={distanceTo=function() return distance end}
local fn700=function() return {FireServer=function() table.insert(sent,clock) end} end
local onWait=function() if clock>=0.1 then grabbing=true end end
local task={wait=function(dt) clock+=dt;onWait() end}
"""+pickup+r"""
assert(fn702(player) and clock<=0.11 and #sent==1 and rotCarriedCharacter==character)
clock=0;grabbing=false;sent={};onWait=function() end
assert(not fn702(player) and #sent<=17)
for i=2,#sent do assert(sent[i]-sent[i-1]>=0.2499,"carry remote retry interval must stay at least 250ms") end
-- Respawning during pickup must not bind a newly spawned victim to the old carry.
clock=0;sent={};onWait=function() player.Character={};grabbing=true end
assert(not fn702(player) and #sent==1)
player.Character=character;grabbing=false;clock=0;sent={};onWait=function() end
character.tags.Unconscious=false;assert(not fn702(player) and #sent==0)
character.tags.Unconscious=true;distance=5;assert(not fn702(player) and #sent==0)
""")

    def test_rot_dialogue_finishes_on_authoritative_jail_without_waiting_for_silence(self):
        delivery=self.part('        local fn703 = function(', '        local function rotTargetDown(')
        self.run_luau(VEC+r"""
local clock=0;local os={clock=function() return clock end};local active=true;local carrying=true;local jail=false
local task={wait=function(t) clock+=t end}
local root={Parent=true,Position=Vector3.new(0,0,0)};local officer={Name="Bounty Officer",GetFullName=function() return "Renova" end,
 FindFirstChild=function() return root end,FindFirstChildWhichIsA=function() return {} end}
local fn701=function() return officer,0 end;local sResult10={root=function() return root end};local num407=9
local rotWalkStatus={SetText=function() end};local rotDestinationMarker={};local fireclickdetector_5=true
local fn697=function() return active end;local fn699=function() return carrying end
local victim={};local rotCarriedCharacter=victim;local tx={character=victim,jailed=false}
local v1345={HasTag=function(_,c) assert(c==victim);return jail end}
local closed=0;local confirmed=0;local tbl364={};local str52="looking for a job"
local fn672=function() end;local print=function() end
local rotDelivery={closeDialogue=function() closed+=1;return true end,identify=function() return victim end,begin=function(c) assert(c==victim);return tx end,
 await=function(t) assert(t==tx and t.jailed and not carrying);confirmed+=1;return true end}
local FResult3={close=function() closed+=1 end,run=function(npc,answers,opts)
 assert(npc==officer and opts.holdPosition==false and opts.shouldRun())
 jail=true;assert(opts.shouldRun(),"Jailed alone must not finish while carry is still active")
 carrying=false;assert(not opts.shouldRun(),"confirmed prison and carry release should end the dialogue immediately")
 return true
end}
"""+delivery+r"""
assert(fn703("Victim") and confirmed==1 and closed==2)
-- Positive marker is the sixth run result, i.e. seventh value in the pcall tuple.
tx.jailed=false;carrying=true;jail=false
FResult3.run=function()
 carrying=false;victim.Parent=nil
 return false,false,nil,true,{},true
end
rotDelivery.await=function(t) assert(t.dialogueSucceeded==true and not t.jailed);confirmed+=1;return true end
assert(fn703("Victim") and confirmed==2)
""")


    def test_four_rot_alts_can_each_confirm_four_deliveries_without_character_dedup_loss(self):
        counter=self.part('        local rotQueueOnCount\n', '        local Maid9 = a1849.Maid')
        ledger=self.part('        rotDelivery.closeDialogue=function(', '        local fn703 = function(')
        self.run_luau('local FResult3={inDialogue=function() return false end,requestClose=function() end}\n'+r"""
local clock=0;local os={clock=function() return clock end};local active=true;local carrying=true
local fn697=function() return active end;local fn699=function() return carrying end
local fn692=function() end;local saved=0;local v1346=0;local rotCarriedCharacter
local qResult4={set=function(_,value) saved=value end};local rotWalkStatus={SetText=function() end}
local players={};local tags={};local v1345={HasTag=function(_,c) return tags[c]==true end}
local getResult26={GetPlayerFromCharacter=function(_,c) return players[c] end}
local task={wait=function(dt) clock+=dt end}
"""+counter+ledger+r"""
local alts={}
for i=1,4 do local c={Parent=true};players[c]={Character=c};table.insert(alts,c) end
local updates=0;rotQueueOnCount=function() updates+=1 end
for round=1,4 do
 for _,character in alts do
  character.Parent=true;players[character].Character=character;tags[character]=false
  carrying=true;rotCarriedCharacter=character
  local tx=rotDelivery.begin(character,true);assert(tx,"each new confirmed pickup has its own transaction")
  -- Existing NPC lookup uses the already armed transaction rather than creating another one.
  assert(rotDelivery.begin(character)==tx)
  if round==4 then
   -- Fast wipe/rejoin can remove the model before the receiver observes its Jailed tag.
   tx.dialogueSucceeded=true;character.Parent=nil;players[character].Character={}
  else
   tx.jailed=true -- latches a transient Jailed event from this pickup even if the tag is gone now
  end
  carrying=false;local before=clock
  assert(rotDelivery.await(tx) and clock-before>=0.1)
  assert(not fn693(character,tx) and not rotDelivery.await(tx),"duplicate callbacks cannot count a delivery twice")
  character.Parent=true;players[character].Character=character
  assert(rotDelivery.begin(character)==nil,"NPC/dialogue replay alone cannot rearm a counted delivery")
 end
end
assert(v1346==16 and saved==16 and updates==16,"four deliveries for each of four alts must produce sixteen")
""")

    def test_rot_respawn_fallback_requires_positive_npc_ack_and_release(self):
        counter=self.part('        local rotQueueOnCount\n', '        local Maid9 = a1849.Maid')
        ledger=self.part('        rotDelivery.closeDialogue=function(', '        local fn703 = function(')
        self.run_luau('local FResult3={inDialogue=function() return false end,requestClose=function() end}\n'+r"""
local clock=0;local os={clock=function() return clock end};local carrying=true
local fn697=function() return true end;local fn699=function() return carrying end
local fn692=function() end;local v1346=0;local qResult4={set=function() end}
local character={Parent=true};local player={Character=character}
local getResult26={GetPlayerFromCharacter=function() return player end}
local v1345={HasTag=function() return false end};local rotWalkStatus={SetText=function() end}
local task={wait=function(dt) clock+=dt end};local rotCarriedCharacter
"""+counter+ledger+r"""
local tx=rotDelivery.begin(character,true);tx.dialogueSucceeded=true;carrying=false
assert(not rotDelivery.await(tx) and v1346==0,"NPC success alone plus dropping carry is insufficient while victim stays present")
assert(rotDelivery.pending==tx,"an acknowledged transaction must survive its confirmation timeout")
rotDelivery.pending=nil -- Start a separate unacknowledged delivery for this negative case.
tx=rotDelivery.begin(character,true);player.Character={}
assert(not rotDelivery.await(tx) and v1346==0,"respawn alone without positive NPC acknowledgement is insufficient")
player.Character=character;tx=rotDelivery.begin(character,true);tx.dialogueSucceeded=true;player.Character={};carrying=true
assert(not rotDelivery.await(tx) and v1346==0,"positive acknowledgement and respawn cannot count before carry is released")
carrying=false;assert(rotDelivery.await(tx) and v1346==1)
""")

    def test_plain_punch_owns_mana_waits_for_tool_and_charge_and_cleans_up_on_failure(self):
        plain=self.part('__L3.bladePlainPunch=function', '__L3.bladeManaPunch=function')
        self.run_luau(r"""
local clock=0;local os={clock=function() return clock end};local __L3={bladeStatus=function() end}
local tool=true;local charging=true;local active=true;local attacks=0;local fail=false
local hum={UnequipTools=function() end}
local character={FindFirstChildOfClass=function() return hum end,
 FindFirstChildWhichIsA=function() return tool end,FindFirstChild=function(_,name) return name=="Charge" and charging end}
local LocalPlayer21={Character=character};local a1723={State={mana={decharge=function() end,
 chargeUntil=function() error("ordinary punches must not charge") end}}}
local landedAt
local fn577=function()
 assert(not tool and not charging and a1723.State.bladeManaOwner)
 if fail then error("temporary input failure") end
 attacks+=1;landedAt=clock+0.1
end
local task={wait=function(dt)
 assert(a1723.State.bladeManaOwner,"Auto Charge must stay excluded throughout tool release and hit confirmation")
 clock+=dt
 if clock>=0.4 then tool=false end
 if clock>=0.6 then charging=false end
 if landedAt and clock>=landedAt then __L3.bladeUnlockAwaiting=false;landedAt=nil end
end}
"""+plain+r"""
for i=1,3 do
 assert(__L3.bladePlainPunch(function() return active end))
 assert(a1723.State.bladeManaOwner==nil and __L3.bladeUnlockAwaiting==nil)
end
assert(attacks==3)
fail=true;assert(not __L3.bladePlainPunch(function() return active end))
assert(a1723.State.bladeManaOwner==nil and __L3.bladeUnlockAwaiting==nil)
fail=false;assert(__L3.bladePlainPunch(function() return active end) and attacks==4,"a transient input failure must permit a later retry")
""")

    def test_displaced_unlock_farm_walks_back_without_restarting_hp_gate(self):
        attack=self.part('        __L3.bladeAttack=function(', '        a1723.Maid:Give(function() if __L3.bladeCombatCleanup')
        self.run_luau(VEC+r"""
local clock=0;local os={clock=function() return clock end};local tbl303={true};local hits=0;local returns=0
local anchor=Vector3.new(0,0,0);local root={Parent=true,Position=Vector3.new(5,0,0)}
local hum={Parent=true,Health=100,AutoRotate=true,MoveTo=function(_,position)
 if (position-anchor).Magnitude<0.01 and (root.Position-anchor).Magnitude>4 then returns+=1 end
 root.Position=position
end}
local character={FindFirstChild=function() return root end,FindFirstChildOfClass=function() return hum end}
local LocalPlayer21={Character=character}
local __L3={bladeFarmAssigned="shriekers",bladeCombatMode="unlock",bladeAimLabel={SetText=function() end},
 bladeCellBounds=function() return {},anchor,Vector3.new(0,0,1) end,
 bladeValue=function(_,fallback) return fallback end,
 bladeAimPlan=function(_,current) return {count=1,position=current,direction=Vector3.new(0,0,1)} end,
 bladePlainPunch=function() hits+=1;return true end}
local fn536=function() end;local fn576=function() return false end
local RaycastParams={new=function() return {} end};local Enum={RaycastFilterType={Exclude=true}}
local v966={FindFirstChild=function() end,Raycast=function(_,position,direction)
 if direction.Y==-9 then return {Position=Vector3.new(position.X,0,position.Z),Normal=Vector3.new(0,1,0)} end
end}
local CFrame={lookAt=function() return {} end}
local task={wait=function(dt) clock+=dt;assert(clock<10,"displaced farm cannot idle indefinitely") end}
"""+attack+r"""
__L3.bladeAttack(function() return hits==3 end,function() return {} end,{})
assert(returns==1 and hits==3 and hum.AutoRotate and __L3.bladeCombatCleanup==nil)
""")


    def test_blade_ultra_skips_dash_training_and_handoff_does_not_require_dash(self):
        ultra=self.part('        __L3.fn638 = function()', '        __L3.fn639 = function()')
        finish=self.part('        __L3.fn636 = function()', '          tbl308[1] = tbl308[1] or {}')+'          return true\n        end\n'
        self.run_luau(r"""
local __L3={bladeEnabled=function() return true end};local tbl303={true};local tbl308={{p7dash=true,p7side=2}}
local confirmed=true;local purchase=true;local visited=true;local approached=true;local finishes=0;local saves=0;local releases=0
local fn534=function() end;local fn546=function() end;local fn542=function() saves+=1 end
local Vector3={new=function() return {} end};local __L2={tbl282={},fn503=function() return confirmed end,fn504=function() return confirmed end}
local fn492=function() error("Blade handoff must not inspect or wait for Mana Dash") end
local task={spawn=function(fn) fn() end}
local Toggles8={ProgGoToKhei={Value=true}}
local a1723={State={mana={chargeUntil=function() error("must not charge after Ultra") end,decharge=function() releases+=1 end}}}
__L3.bladeDraugVisit=function() return visited end
__L3.bladeTrainerApproach=function() return approached end
__L3.bladeTrainPurchase=function() return purchase end
__L3.bladeTrainWait=function() end
"""+finish+r"""
local finishGuard=__L3.fn636
__L3.fn636=function() assert(finishGuard());finishes+=1 end
"""+ultra+r"""
__L3.fn638();assert(finishes==1 and releases==1 and tbl308[1].p7dash==nil and tbl308[1].p7side==nil and saves==1)
confirmed=false;__L3.fn638();assert(finishes==1,"Ultra confirmation remains required")
confirmed=true;purchase=false;__L3.fn638();assert(finishes==1,"failed purchase cannot advance")
purchase=true;visited=false;__L3.fn638();assert(finishes==1,"Draug visit remains required")
visited=true;tbl303[1]=false;__L3.fn638();assert(finishes==1,"stopped bot cannot hand off")
""")


    def test_manual_stage_selection_preserves_counters_and_checks_stop_and_world(self):
        selector=self.part('        __L3.bladeStartStages={', '        __L3.bladeCount=function(')
        self.run_luau(r"""
local __L3={};local tbl303={false};local num274=2;local game={PlaceId=1}
local saved={phase="DONE",bladeDamage=6704,bladeFistDamage=144,bladeUnlockHits=3,
 bladeRotCount=11,bladeTraining={jagen={confirmed=1}},boundInn="Castle Sanctuary",runId="old"}
local fn541=function() return table.clone(saved) end;local tbl308={};local writes=0;local removed={}
local fn542=function() writes+=1;saved=tbl308[1] end
local qResult3={remove=function(key) removed[key]=true end}
"""+selector+r"""
assert(not __L3.bladeSelectStart("Resume") and writes==0)
assert(__L3.bladeSelectStart("7 - Draug e Ultra (Jagen)"))
assert(saved.phase=="P7" and saved.bladePhase=="P7" and saved.bladeStartSpawnDone and saved.bladeSpawnTransitionAllowed)
assert(saved.bladeDamage==6704 and saved.bladeFistDamage==144 and saved.bladeUnlockHits==3 and saved.bladeRotCount==11)
assert(saved.bladeTraining.jagen.confirmed==1 and saved.boundInn=="Castle Sanctuary" and saved.runId=="old")
assert(removed.prog_pathpoint and removed.prog_lastpos)
for _,key in {"bladeCoreRunning","bladeMenuPause"} do
 __L3[key]=true;assert(not pcall(__L3.bladeSelectStart,"1 - Alana: Silver e itens"));__L3[key]=nil
end
tbl303[1]=true;assert(not pcall(__L3.bladeSelectStart,"1 - Alana: Silver e itens"));tbl303[1]=false
assert(writes==1)
assert(not pcall(__L3.bladeSelectStart,"Khei - retomar sequencia") and writes==1)
assert(__L3.bladeSelectStart("P5 (zombie scrooms)") and saved.phase=="B1_XP","old saved selector values remain compatible")
assert(__L3.bladeSelectStart("1 - Alana: Silver e itens") and not saved.bladeStartSpawnDone and not saved.bladeSpawnTransitionAllowed)
assert(saved.bladeDamage==6704 and saved.bladeRotCount==11,"selecting a stage must not silently erase confirmed progress")
game.PlaceId=2
assert(not pcall(__L3.bladeSelectStart,"7 - Draug e Ultra (Jagen)"))
assert(__L3.bladeSelectStart("Khei - retomar sequencia") and saved.phase=="KHEI")
assert(not pcall(__L3.bladeSelectStart,"unknown stage"))
""")

    def test_manual_stage_is_consumed_only_after_start_and_training_needs_no_rot_alts(self):
        click=self.part('        __L3.progStartClick=function()', '        v1012 = progressionTab:AddButton(')
        validation=self.part('        __L3.bladeValidateSetup=function(', '        a1723.Maid:Give(__L3.bladeReleaseSetup)')
        self.run_luau(r"""
local __L3={bladeSetupReady=true,num326=-math.huge,progStatusLabel={SetText=function() end}}
local tbl303={false};local selected=0;local started=0;local value="7 - Draug e Ultra (Jagen)";local fail=false
local Options8={ProgStartPhase={Value=value,SetValue=function(self,v) self.Value=v end}}
local a1723={State={}};local iResult5={allow=function() return true end};local tick=function() return 10 end
__L3.bladeSelectStart=function(v) assert(v==value);selected+=1;return true end
__L3.fn648=function() started+=1;if fail then error("missing capability") end;tbl303[1]=true end
local fn535=function() end;local fn534=function() end;local v1009=function() tbl303[1]=false end
__L3.bladeReleaseSetup=function() end
local fn531=function() end;local fn532=function() end;local qResult3={remove=function() end}
local newResult61={DoCleaning=function() end}
"""+click+r"""
__L3.progStartClick();assert(selected==1 and started==1 and Options8.ProgStartPhase.Value=="Resume")
tbl303[1]=false;__L3.num326=-math.huge;Options8.ProgStartPhase.Value=value;fail=true
__L3.progStartClick();assert(Options8.ProgStartPhase.Value==value and not tbl303[1],"failed start must keep the selected stage available")
local game={PlaceId=1};local num274=2;local firetouchinterest=true;local fireclickdetector=true
local Toggles8={AutoBag={}};Options8.BagRange={}
__L3.bladeRoute=table.create(14,true);__L3.bladeCellBounds=function() return {} end
__L3.bladeIO={available=function() return true end};a1723.State={}
"""+validation+r"""
local run={BladeOrderly="Rots",BladeFarm="Shriekers",BladeSpeed=100,alts={}}
assert(pcall(__L3.bladeValidateSetup,run,"P7") and pcall(__L3.bladeValidateSetup,run,"B3_TRAIN"))
assert(not pcall(__L3.bladeValidateSetup,run,"B1_XP"),"XP/ROT requirements still apply to earlier stages")
""")
        self.assertIn('progressionTab:AddDropdown("ProgStartPhase"',self.source)
        self.assertNotIn('__L3.hiddenSetup:AddDropdown("ProgStartPhase"',self.source)


    def test_khei_proximity_reaches_menu_or_hop_independently_of_gaia_hop_setting(self):
        helpers=self.part('__L3.bladeThreatDistance=function()', '        __L3.bladeEnabled=function()')
        action=self.part('local fn558 = function(', '        local fn559 = function()')
        danger=self.part('        tbl309[1] = function()', '        local fn586 = function(')
        start='function(X, D, j, I, l, Z, g, x, i, y, Q, A, F, n, c, Y, f, r, H, e, h, q, s, proximityDistance)'
        native=self.part(start,'  function(X, D, j)').rstrip().removesuffix(',')
        self.run_luau(VEC+r"""
local now=100;local tick=function() return now end;local game={PlaceId=2};local num274=2
local tbl303={true};local tbl304={false};local tbl309={};local tbl312={0}
local __L3={bladeEnabled=function() return true end,bladeValue=function() return false end}
local a1723={State={}};local __L2={fn512=function(_,p) return p.ally==true end}
local Options8={ProgProximity={Value=0},ProgKheiProximity={Value=500}}
local Toggles8={ProgStayInServer={Value=false},ProgKheiStayInServer={Value=true}}
local menus=0;local hops=0;local dangerOn=true
local fn557=function() hops+=1;tbl303[1]=false;return true end
__L3.bladePauseForMenu=function() menus+=1;tbl303[1]=false;return true end
"""+helpers+action+danger+r"""
local function character(x) return {FindFirstChild=function(_,key) if key=="HumanoidRootPart" then return {Position=Vector3.new(x,0,0)} end end} end
local self={Character=character(0)};local ally={Name="Ally",Character=character(1),ally=true}
local enemy={Name="Enemy",Character=character(300)};local players={GetPlayers=function() return {self,ally,enemy} end}
local factory="""+native+r"""
local watcher=factory({HasTag=function() return dangerOn end},self,Options8,0,players,
 {RANGE={opalHold=0},allowed=function() return false end},Toggles8,function() end,a1723,function() end,
 __L2.fn512,function(p) return p.Name end,tbl309,{0},{},function() return 0 end,fn558,{0},tbl303,{0},{0},{true},function() return false end,__L3.bladeThreatDistance)
watcher(0.1);assert(menus==1 and hops==0,"Danger escape cannot bypass Stay In Server or stop the bot before menu handling")
tbl303[1]=true;dangerOn=false;Toggles8.ProgKheiStayInServer.Value=false
watcher(0.1);assert(hops==1 and menus==1,"Khei hops cannot be blocked by Gaia BladeAllowHop=false")
tbl303[1]=true;Options8.ProgKheiProximity.Value=0;watcher(0.1);assert(hops==1 and menus==1)
game.PlaceId=1;watcher(0.1);assert(hops==1 and menus==1,"Khei distance must not leak into Gaia")
Options8.ProgProximity.Value=500;watcher(0.1);assert(hops==1 and menus==1,"Gaia still respects its existing Allow hops setting")
Toggles8.ProgStayInServer.Value=true;watcher(0.1);assert(menus==2 and hops==1)
""")

    def test_skip_illusionist_detects_observe_without_spawn_and_respects_world_and_allies(self):
        identify=self.part('        local fn553 = function(', '        local getServerValue =')
        detect=self.part('local fn563 = function(', '        local fn564 = function(')
        self.run_luau(r"""
local game={PlaceId=2};local num274=2;local tbl303={true};local LocalPlayer21={}
local observe=true;local equipped=false;local observing=false;local mindMage=false;local ally=false;local super=false
local backpack={FindFirstChild=function(_,name) return name=="Observe" and observe and {} or nil end}
local enemy={Name="Illu",FindFirstChildOfClass=function() return backpack end}
local a1723={State={}};local __L2={fn512=function() return ally end}
local Toggles8={ProgSkipIllusionist={Value=true},ProgKheiSkipIllusionist={Value=false},ProgMenuIllusionistSuper={Value=false}}
local fn562=function() return game.PlaceId==num274 or super end
local GResult={isIllusionist=function() return mindMage end};local fn549=function(p) return p.Name end
local reactions=0;local actionResult=true;local fn558=function() reactions+=1;return actionResult end
local __L3={bladeThreatDistance=function() return 0 end}
"""+identify+detect+r"""
assert(fn553(enemy),"Observe in Backpack must identify an illusionist even before Character exists")
assert(not fn563(enemy,true) and reactions==0,"Gaia skip cannot enable Khei skip")
Toggles8.ProgKheiSkipIllusionist.Value=true;assert(fn563(enemy,true) and reactions==1)
ally=true;assert(not fn563(enemy,true) and reactions==1);ally=false
actionResult=false;assert(not fn563(enemy,true),"a blocked/failed action must not be reported as handled")
actionResult=true;observe=false
assert(not fn563(enemy,true))
enemy.Character={FindFirstChild=function(_,name) return ((name=="Observe" and equipped) or (name=="Observing" and observing)) and {} or nil end}
equipped=true;assert(fn563(enemy,true));equipped=false;observing=true;assert(fn563(enemy,true))
observing=false;mindMage=true;assert(fn563(enemy,true));mindMage=false
observe=true;game.PlaceId=1;assert(not fn563(enemy,true),"Gaia's Super requirement remains in effect")
super=true;assert(fn563(enemy,true))
Toggles8.ProgSkipIllusionist.Value=false;assert(not fn563(enemy,true),"Khei skip cannot enable Gaia skip")
""")

    def test_khei_spawn_binding_disables_deliberate_kill_but_gaia_keeps_existing_reset(self):
        call=self.part('local setInnResult = HResult.setInn(a1781, {','          fn536(false)')
        self.run_luau(r'''
local game={PlaceId=3541987450};local num274=3541987450;local tbl303={true}
local fn547=function() end;local fn534=function() end;local a1781="Cavern"
local expected=false;local HResult={setInn=function(name,opts)
 assert(name==a1781 and opts.breakJoints==expected)
 assert(opts.onBeforeBreak==(expected and fn547 or nil))
 return true
end}
'''+call+r'''
assert(setInnResult);game.PlaceId=5208655184;expected=true
'''+call+r'''
assert(setInnResult)
''')

    def test_inn_release_clears_fall_momentum_before_reenabling_physics(self):
        release=self.part('      local fn486 = function(a1693)','      tbl252.waitSettled = function(')
        self.run_luau(VEC+r'''
Vector3.zero=Vector3.new(0,0,0)
local Enum={HumanoidStateType={Freefall=5}}
local root={AssemblyLinearVelocity=Vector3.new(0,-150,0),AssemblyAngularVelocity=Vector3.new(2,3,4)}
local head={Name="Head",CanCollide=false,IsA=function() return true end}
local hum={SetStateEnabled=function(_,s,v)
 assert(s==5 and v and root.AssemblyLinearVelocity.Magnitude==0 and root.AssemblyAngularVelocity.Magnitude==0)
end}
local character={FindFirstChild=function() return root end,FindFirstChildOfClass=function() return hum end,
 GetDescendants=function() return {head} end}
'''+release+r'''
fn486(character);assert(head.CanCollide);fn486(nil)
''')

    def test_rot_navigation_uses_reached_signal_when_low_fps_misses_waypoint_radius(self):
        walk=self.part('        local function rotWalkTo(', '        rotSupplier.flyTo=')
        self.run_luau(VEC+r'''
local clock=0;local os={clock=function() return clock end}
local Enum={RaycastFilterType={Exclude=1},PathStatus={Success=1},PathWaypointAction={Jump=1}}
local typeof=function(v) return getmetatable(v)==Vec and "Vector3" or type(v) end
local RaycastParams={new=function() return {} end}
local root={Position=Vector3.new(0,0,0)};local moves=0;local alive=0;local destroyed=0
local callback
local function signal(cbslot)
 return {Connect=function(_,fn)
  alive+=1;if cbslot then callback=fn end
  local live=true
  return {Disconnect=function() if live then alive-=1;live=false end end}
 end}
end
local hum={Parent=true,Health=100,MoveToFinished=signal(true)}
hum.MoveTo=function(_,p)
 moves+=1
 if moves==1 then root.Position=Vector3.new(8,0,0);callback(true)
 elseif moves==2 then root.Position=Vector3.new(20,0,0);callback(true) end
end
local character={FindFirstChildOfClass=function() return hum end}
local LocalPlayer24={Character=character};local sResult10={root=function() return root end}
local rotDestinationMarker={};local rotWalkStatus={SetText=function() end}
local fn697=function() return true end;local getResult26={GetPlayers=function() return {} end}
local v1341={FindFirstChild=function() end,Raycast=function() end}
local game={GetService=function() return {CreatePath=function()
 return {Status=1,Blocked=signal(false),ComputeAsync=function() end,
 GetWaypoints=function() return {{Position=Vector3.new(0,0,0)},{Position=Vector3.new(10,0,0)},{Position=Vector3.new(20,0,0)}} end,
 Destroy=function() destroyed+=1 end}
end} end}
local task={wait=function(t) clock+=math.ceil(t*15)/15 end}
'''+walk+r'''
assert(rotWalkTo(Vector3.new(20,0,0),function() return true end,1))
assert(moves==3 and destroyed==1 and alive==0,"arrival must advance without replanning or leaking path signals")
''')

    def test_rot_delivery_at_fifteen_fps_approaches_settles_and_accepts_delayed_server_reply(self):
        delivery=self.part('        local fn703 = function(', '        local function rotTargetDown(')
        self.run_luau(VEC+r'''
local clock=0;local os={clock=function() return clock end}
local carrying=true;local jail=false;local walks=0;local confirmed=0;local calls=0
local root={Position=Vector3.new(8,0,0),AssemblyLinearVelocity=Vector3.new(5,0,0)}
local npcRoot={Parent=true,Position=Vector3.new(0,0,0)}
local officer={Name="Bounty Officer",GetFullName=function() return "Renova" end,
 FindFirstChild=function() return npcRoot end,FindFirstChildWhichIsA=function() return {MaxActivationDistance=9} end}
local fn701=function() return officer,8 end;local sResult10={root=function() return root end};local num407=9
local rotWalkStatus={SetText=function() end};local rotDestinationMarker={};local fireclickdetector_5=true
local fn697=function() return true end;local fn699=function() return carrying end
local victim={};local rotCarriedCharacter=victim;local tx={character=victim,jailed=false}
local v1345={HasTag=function() return jail end};local tbl364={};local str52="looking for a job"
local fn672=function() end;local print=function() end
local task={wait=function(t)
 clock+=math.ceil(t*15)/15
 if clock>=0.4 then root.AssemblyLinearVelocity=Vector3.new(0,0,0) end
end}
local rotWalkTo=function(destination,keepGoing,range)
 assert(keepGoing() and destination()==npcRoot.Position);walks+=1
 root.Position=Vector3.new(range,root.Position.Y,0);return true
end
local rotDelivery={closeDialogue=function() return true end,identify=function() return victim end,begin=function() return tx end,await=function(t)
 assert(t.jailed and not carrying);confirmed+=1;return true
end}
local FResult3={close=function() end,run=function(npc,answers,opts)
 calls+=1;assert(npc==officer and opts.holdPosition==false and opts.timeout>=8)
 assert(clock>=0.6 and root.AssemblyLinearVelocity.Magnitude==0)
 local start=clock
 while clock-start<8 do assert(opts.shouldRun());task.wait(1/15) end
 jail=true;carrying=false;assert(not opts.shouldRun());return true
end}
'''+delivery+r'''
assert(fn703("Victim") and walks==1 and confirmed==1 and calls==1)
carrying=true;jail=false;tx={character=victim,jailed=false};root.Position=Vector3.new(8,6,0)
assert(fn703("Victim") and walks==2 and confirmed==2 and calls==2)
''')


    def test_rot_failed_dialogue_retries_without_twelve_second_confirmation_stall(self):
        ledger=self.part('        rotDelivery.closeDialogue=function(', '        local fn703 = function(')
        self.run_luau('local FResult3={inDialogue=function() return false end,requestClose=function() end}\n'+r'''
local clock=10;local os={clock=function() return clock end};local carrying=true;local jail=false
local waits=0;local counts=0;local victim={Parent=true};local rotCarriedCharacter=victim
local rotDelivery={counted={}};local v1345={HasTag=function() return jail end}
local fn697=function() return true end;local fn699=function() return carrying end
local fn693=function() counts+=1;return true end;local rotWalkStatus={SetText=function() end}
local onWait=function() end
local task={wait=function(t) waits+=1;clock+=t;onWait() end}
'''+ledger+r'''
local tx=rotDelivery.begin(victim,true)
assert(not rotDelivery.await(tx,true) and waits==0 and counts==0)
assert(rotDelivery.pending==tx and rotCarriedCharacter==victim and tx.nextDialogueAt==10.5)
-- Once the officer acknowledges, wait for delayed authoritative jail/release; never race another pickup.
tx.dialogueSucceeded=true;local started=clock
onWait=function() if clock-started>=4 then jail=true;carrying=false end end
assert(rotDelivery.await(tx,true) and counts==1 and clock-started>=4.1)
assert(rotDelivery.pending==nil and rotCarriedCharacter==nil)
''')

    def test_rot_dialogue_helper_exits_on_positive_server_line_before_silence_timeout(self):
        run=self.part('      tbl241.run = function(', '      return tbl241\n')
        self.run_luau(r'''
local clock=0;local tick=function() return clock end;local inside=false;local callback;local due;local sent=false
local exits=0;local disconnected=0;local task={}
local remote={IsA=function() return true end,FireServer=function(_,data) if data.exit then exits+=1 end end}
remote.OnClientEvent={Connect=function(_,cb) callback=cb;return {Disconnect=function() disconnected+=1 end} end}
task.wait=function(t)
 clock+=t
 if due and clock>=due and not sent then sent=true;callback({speaker="Bounty Officer",msg="make the realm just a bit safer",choices={}}) end
end
local fn463=function() return 0.8 end;local fn464=function() return true end
local tbl241={inDialogue=function() return inside end,requestClose=function(r) r:FireServer({exit=true}) end}
local sResult5={root=function() return nil end};local v843={};local v846
local v844={FindFirstChild=function() return {GetChildren=function() return {remote} end} end}
local detector={IsA=function() return true end}
local fireclickdetector_2=function() inside=true;due=clock+4 end
'''+run+r'''
local a,b,c,d,e,positive=tbl241.run(detector,{}, {openWait=0,holdPosition=false,
 stopOnSuccess=true,successWhen={"make the realm just a bit safer"},answerDelay=0.1,timeout=12,silence=6})
assert(positive and sent and disconnected==1)
assert(clock<5 and exits==1,"success must return promptly, without waiting for silence/timeout or extra exit retries")
''')


    def test_rot_batch_continues_next_frame_but_respects_stop_turn_and_sixteen_goal(self):
        batch=self.part('        local function rotCollectBatch()', '        local rotWalkElapsed =')
        self.run_luau(r'''
local enabled=true;local turn=true;local rotQueueEntry={progress=14};local calls=0;local frames=0
local fn697=function() return enabled and turn end;local fn670=function() return true end
local task={wait=function() frames+=1 end}
local rotCollectSelected=function() calls+=1;if rotQueueEntry then rotQueueEntry.progress+=1 end;return true end
'''+batch+r'''
rotCollectBatch();assert(calls==2 and frames==2 and rotQueueEntry.progress==16,"never collect a seventeenth ROT")
rotQueueEntry=nil;calls=0;frames=0
task.wait=function() frames+=1;enabled=false end
rotCollectBatch();assert(calls==1 and frames==1,"Stop between deliveries prevents another pickup")
enabled=true;calls=0;task.wait=function() turn=false end
rotCollectBatch();assert(calls==1,"queue ownership must be rechecked before every pickup")
turn=true;calls=0;rotCollectSelected=function() calls+=1;return false end
rotCollectBatch();assert(calls==1,"unconfirmed delivery or no victim cannot spin")
calls=0;task.wait=function() end;rotCollectSelected=function() calls+=1;return true end
rotCollectBatch();assert(calls==4,"bounded batch yields back to the main worker")
''')

    def test_fast_rot_confirmation_requires_stable_release_and_retains_jail_evidence(self):
        ledger=self.part('        rotDelivery.closeDialogue=function(', '        local fn703 = function(')
        self.run_luau('local FResult3={inDialogue=function() return false end,requestClose=function() end}\n'+r'''
local clock=0;local os={clock=function() return clock end};local carrying=false;local counts=0
local victim={Parent=true};local rotCarriedCharacter=victim;local rotDelivery={counted={}}
local v1345={HasTag=function() return true end}
local fn697=function() return true end;local fn699=function() return carrying end
local fn693=function() counts+=1;assert(clock>=0.3);return true end
local rotWalkStatus={SetText=function() end}
local task={wait=function(t)
 clock+=t
 -- A brief release followed by a still-carried marker must restart the stable interval.
 carrying=clock>=0.05 and clock<0.2
end}
'''+ledger+r'''
local tx={character=victim,jailed=true};rotDelivery.pending=tx
assert(rotDelivery.await(tx) and counts==1 and clock<0.5)
assert(rotDelivery.pending==nil and rotCarriedCharacter==nil)
''')


    def test_stay_intercepts_direct_hop_hard_stop_death_and_moderator_without_exit(self):
        direct=self.part('        local fn557 = function(', '        local v1013\n')
        hard=self.part('        local fn544 = function(', '        local fn545 = function(')
        death=self.part('        local fn550 = function()', '        local fn551 = function(')
        moderator=self.part('        local fn561 = function(', '        local fn562 = function(')
        self.run_luau(r'''
local menus=0;local saves=0;local tbl303={true};local tbl304={false};local tbl308={{phase="B1_XP",boundInn="Cavern",bladeDamage=6400}}
local __L3={bladeStayHere=function() return true end,bladePauseForMenu=function() menus+=1;return true end}
local fn534=function() end;local fn542=function() saves+=1 end
local fn558=function(reason) assert(reason:find("Moderator"));menus+=1 end
'''+direct+hard+death+moderator+r'''
assert(fn557("forced path") and not tbl304[1] and tbl303[1])
fn544("error");fn550();fn561({Name="Mod"})
assert(menus==4 and saves==1 and tbl308[1].boundInn==nil and tbl308[1].bladeDamage==6400)
''')

    def test_shared_stay_exit_menus_once_waits_manual_play_and_does_not_resume_terminal_run(self):
        helper=self.part('        a1723.State.bladeStayHere=__L3.bladeStayHere', '        a1723.Maid:Give(function()\n          __L3.bladeMenuPause=nil;__L3.bladeTerminalMenu=nil')
        self.run_luau(r'''
local stay=true;local paused=0;local stopped=0;local forced=0;local menu=true;local spawned=false
local __L3={bladeStayHere=function() return stay end,bladePauseForMenu=function() paused+=1;return true end}
local a1723={State={}};local tbl303={true}
local v1009=function(manual) assert(manual);stopped+=1;tbl303[1]=false end
local fn497=function() return spawned end
local threads={};local task={spawn=function(fn) table.insert(threads,coroutine.create(fn)) end,wait=function() coroutine.yield() end}
local vResult5={forceMenu=function(active) assert(active());forced+=1;return true end,startMenu=function() return menu end}
local function step() for _,t in threads do if coroutine.status(t)~="dead" then local ok,err=coroutine.resume(t);assert(ok,err) end end end
'''+helper+r'''
assert(a1723.State.bladeMenuInsteadOfLeave("proximity") and paused==1)
assert(a1723.State.bladeMenuInsteadOfLeave("finished",true) and stopped==1)
assert(a1723.State.bladeMenuInsteadOfLeave("duplicate",true) and #threads==1)
step();for i=1,10 do step() end
assert(forced==1 and a1723.State.bladeManualMenu and not tbl303[1])
menu=false;step();assert(a1723.State.bladeManualMenu)
spawned=true;step();assert(not a1723.State.bladeManualMenu and not tbl303[1],"completion must not restart itself")
stay=false;assert(not a1723.State.bladeMenuInsteadOfLeave("normal exit",true) and #threads==1)
''')

    def test_rot_supplier_stay_blocks_rejoin_and_auto_play_until_manual_spawn(self):
        rejoin=self.part('        local fn688 = function(afterWipe)', '        local fn689 = function()')
        play=self.part('        rotSupplier.ensurePlaying=function()', '        local fn687 = function(')
        self.run_luau(r'''
local menus=0;local a1849={State={bladeMenuInsteadOfLeave=function(reason,terminal) assert(terminal);menus+=1;return true end}}
local rotSupplier={rejoining=true,status={SetText=function() end}}
'''+rejoin+r'''
assert(not fn688() and menus==1 and not rotSupplier.rejoining)
local clock=0;local os={clock=function() return clock end};local tbl365={true};local menu=true;local waits=0;local clicks=0
a1849.State.bladeManualMenu=true
local task={wait=function(t)
 clock+=t;waits+=1
 if waits==4 then menu=false;a1849.State.bladeManualMenu=false end
end}
local sResult10={root=function() return menu and nil or {} end}
local vResult6={startMenu=function() return menu end,clickPlay=function() clicks+=1 end}
'''+play+r'''
assert(rotSupplier.ensurePlaying() and waits==4 and clicks==0)
''')

    def test_global_safety_termination_uses_menu_override_before_starting_kick_loop(self):
        terminate=self.part('      local safeTerminate = function(', '      tbl743.State.safeTerminate =')
        self.run_luau(r'''
local flag165=false;local calls=0;local spawns=0
local tbl743={State={bladeMenuInsteadOfLeave=function(reason,terminal) assert(reason=="test" and terminal);calls+=1;return true end}}
local task={spawn=function() spawns+=1 end}
'''+terminate+r'''
safeTerminate("test");assert(calls==1 and spawns==0)
tbl743.State.bladeMenuInsteadOfLeave=function() return false end
safeTerminate("test");assert(spawns==1,"Stay disabled keeps existing termination behavior")
''')


    def test_mode23_adds_existing_and_joining_players_to_persistent_allies_in_one_batch(self):
        update=self.part('        local fn1104 = function()', '        local toggleFriend = function(')
        ally=self.part('      __L2.fn512 = function(', '      __L2.fn513 = function(')
        self.run_luau(r'''
local enabled=true;local writes=0;local LocalPlayer33={Name="Self",UserId=1}
local first={Name="First",UserId=2};local second={Name="Second",UserId=3};local roster={LocalPlayer33,first}
local getResult42={GetPlayers=function() return roster end};local res464={};local Options17={}
local a11260={State={blade23Enabled=function() return enabled end}}
local fn1094=function(data) writes+=1;assert(data[1]==nil) end
local __L2={}
'''+update+ally+r'''
fn1104();assert(writes==1 and res464[2]=="First")
fn1104();assert(writes==1,"unchanged roster must not rewrite the friend file")
table.insert(roster,second);fn1104();assert(writes==2 and res464[3]=="Second")
assert(__L2.fn512(a11260,second))
enabled=false;local third={Name="Third",UserId=4};table.insert(roster,third);fn1104()
assert(writes==2 and res464[2]=="First" and res464[3]=="Second" and res464[4]==nil,"disabling the mode keeps saved allies")
''')

    def test_mode23_automatically_picks_only_nearby_free_downed_nonreceivers(self):
        names=self.part('        local fn698 = function()', '        local fn699 = function()')
        collect=self.part('        local function rotCollectSelected()', '        local rotWalkElapsed =')
        self.run_luau(VEC+r'''
local enabled=true;local carrying=false;local LocalPlayer24={Name="Self",UserId=1}
local a1849={State={blade23Enabled=function() return enabled end}}
local roster={LocalPlayer24};local byName={};local chosen
local function add(name,id,distance,down,jailed,carried)
 local tags={Unconscious=down,Jailed=jailed}
 local p={Name=name,UserId=id,Parent=true,distance=distance,Character={tags=tags,
 FindFirstChild=function(_,key) return key=="Carried" and carried and {IsA=function() return false end} or nil end}}
 table.insert(roster,p);byName[name]=p;return p
end
local near=add("Near",2,3,true);add("Far",3,31,true);add("Awake",4,1,false)
add("Jailed",5,1,true,true);add("Held",6,1,true,false,true);add("Receiver",7,1,true)
local getResult26={GetPlayers=function() return roster end};local Options9={RotAlts={Value={}}}
local fn697=function() return true end;local fn699=function() return carrying end
local rotDelivery={closeDialogue=function() return true end,};local rotPickupRetry={};local queueRoster=function() return {{userId=7}} end
local rotTargetDown=function(c) return c and c.tags.Unconscious end
local v1345={HasTag=function(_,c,key) return c.tags[key] end}
local MResult={playerByName=function(n) return byName[n] end,distanceTo=function(p) return p.distance end}
local rotWalkStatus={SetText=function() end}
local fn702=function(p) chosen=p;return true end;local fn703=function() return true end
local rotWalkTo=function() error("no distant pursuit") end
'''+names+collect+r'''
assert(#fn698()==6,"server roster is discovered without selected Alts and excludes self")
assert(rotCollectSelected() and chosen==near)
near.Character.tags.Unconscious=false;chosen=nil
assert(not rotCollectSelected() and chosen==nil,"31-stud downed players and ineligible nearby players cannot be collected")
enabled=false;assert(#fn698()==0,"manual mode retains the selected-alt requirement")
''')

    def test_mode23_receiver_role_and_saved_setup_allow_no_selected_alts(self):
        role=self.part('        local fn670 = function()', '        local fn671 = function()')
        capture=self.part('        __L3.bladeCaptureSetup=function(', '        __L3.bladeValidateSetup=function(')
        validation=self.part('        __L3.bladeValidateSetup=function(', '        a1723.Maid:Give(__L3.bladeReleaseSetup)')
        self.run_luau(r'''
local enabled=true;local a1849={State={blade23Enabled=function() return enabled end}}
local rotSupplier={};local Options9={RotAlts={Value={}}}
'''+role+r'''
assert(fn670());rotSupplier.explicitSupplier=true;assert(not fn670(),"the victim must not turn into a receiver")
a1849.State.bladeRunAlts={};assert(fn670());enabled=false;assert(not fn670())
local __L3={bladeValue=function() return 33 end};local Options8={};local Toggles8={Blade23Mode={Value=true},AutoBag={}}
local game={PlaceId=1};local num274=2;local firetouchinterest=true;local fireclickdetector=true
Options8.BagRange={};__L3.bladeRoute=table.create(14,true);__L3.bladeIO={available=function() return true end}
local a1723={State={}}
'''+capture+validation+r'''
local saved={bladeRunConfig={version=2,Blade23Mode=false,BladeOrderly="Rots",BladeFarm="Zombie Scrooms",BladeSpeed=100,alts={}}}
local run=__L3.bladeCaptureSetup(saved);assert(run.Blade23Mode and not next(run.alts))
assert(pcall(__L3.bladeValidateSetup,run,"B2_ORDERLY"))
Toggles8.Blade23Mode.Value=false;run=__L3.bladeCaptureSetup(saved)
assert(not run.Blade23Mode and not pcall(__L3.bladeValidateSetup,run,"B2_ORDERLY"))
Options8.RotAlts={Value={SupplierA=true,SupplierB=true}}
run=__L3.bladeCaptureSetup(saved)
assert(run.alts.SupplierA and run.alts.SupplierB and not next(saved.bladeRunConfig.alts),"resume must use the currently selected alts without mutating the old run")
assert(pcall(__L3.bladeValidateSetup,run,"B2_ORDERLY"))
''')

    def test_mode23_uses_frozen_run_setting_until_setup_is_released(self):
        mode=self.part('        a1723.State.blade23Enabled=function()', '        __L3.bladeEnabled=function()')
        self.run_luau(r'''
local game={PlaceId=5208655184}
local a1723={State={}};local __L3={};local Toggles8={Blade23Mode={Value=true}}
'''+mode+r'''
assert(a1723.State.blade23Enabled())
game.PlaceId=3541987450;assert(not a1723.State.blade23Enabled(),"Khei cannot enable 23 from a saved toggle")
__L3.bladeRunConfig={Blade23Mode=true};assert(not a1723.State.blade23Enabled(),"Khei cannot enable 23 from frozen run settings")
game.PlaceId=14341521240;assert(not a1723.State.blade23Enabled(),"other places cannot enable Gaia mode")
game.PlaceId=5208655184
__L3.bladeRunConfig={Blade23Mode=false};assert(not a1723.State.blade23Enabled())
__L3.bladeRunConfig={Blade23Mode=true};Toggles8.Blade23Mode.Value=false
assert(a1723.State.blade23Enabled())
__L3.bladeRunConfig=nil;assert(not a1723.State.blade23Enabled())
''')


    def test_rot_pickup_handles_delayed_carried_then_grabbing_at_fifteen_fps_and_high_ping(self):
        pickup=self.part('        local fn702 = function(', '        local rotWalkStatus =')
        self.run_luau(r'''
local clock=0;local os={clock=function() return clock end};local active=true;local grabbing=false;local held=false;local sent={}
local LocalPlayer24={GetNetworkPing=function() return 0.4 end}
local marker={IsA=function(_,kind) return kind=="BoolValue" end,Value=true}
local character={FindFirstChild=function() return held and marker or nil end}
local player={Parent=true,Character=character};local rotCarriedCharacter;local armed=0
local rotDelivery={snapshotCarried=function() return {} end,identify=function() return character end,
 begin=function(c,fromPickup) assert(c==character and fromPickup);armed+=1;return {} end}
local fn697=function() return active end;local fn699=function() return grabbing end
local v1345={HasTag=function(_,_,tag) return tag=="Unconscious" end}
local MResult={distanceTo=function() return 3 end}
local fn700=function() return {FireServer=function() table.insert(sent,clock) end} end
local onWait=function() held=clock>=0.2;grabbing=clock>=0.8 end
local task={wait=function(t) clock+=math.ceil(t*15)/15;onWait() end}
'''+pickup+r'''
assert(fn702(player) and #sent==1 and armed==1 and rotCarriedCharacter==character and clock<1)
clock=0;grabbing=false;sent={};armed=0;held=true
assert(not fn702(player) and #sent==0,"do not interfere with a victim already held before our attempt")
clock=0;held=false;sent={};onWait=function() end
assert(not fn702(player) and #sent==4 and armed==0)
for i=2,#sent do assert(sent[i]-sent[i-1]>=0.89,"retry must allow high-ping replication before resending Carry") end
clock=0;sent={};onWait=function() active=false end
assert(not fn702(player) and #sent==1 and armed==0,"Stop cannot arm a delivery while waiting for acknowledgement")
''')


    def test_supplier_jail_recovery_requires_new_healthy_character_even_after_tag_disappears_and_timeout(self):
        recovery=self.part('        rotSupplier.jailBlocked=function(', '        local fn681 = function()')
        self.run_luau(r'''
local clock=0;local os={clock=function() return clock end};local tbl365={true};local jail=true;local resets=0
local root={};local hum={Health=100};local new={FindFirstChild=function() return clock>=32 and root or nil end,
 FindFirstChildOfClass=function() return hum end}
local old={FindFirstChild=function() return root end,FindFirstChildOfClass=function() return hum end}
local LocalPlayer24={Character=old};local rotSupplier={settings={},status={SetText=function() end}}
local v1345={HasTag=function() return jail end}
local sResult10={clearVeil=function() end,kill=function() resets+=1 end}
local task={wait=function(t)
 clock+=t;jail=false
 if clock>=31 then LocalPlayer24.Character=new end
end}
'''+recovery+r'''
assert(rotSupplier.jailBlocked() and rotSupplier.jailCharacter==old)
assert(rotSupplier.recoverJail() and clock>=32.5 and resets>=10)
assert(rotSupplier.jailCharacter==nil and not rotSupplier.jailBlocked())
-- Stop preserves the old-character latch; a restart cannot fly the jailed avatar away.
LocalPlayer24.Character=old;rotSupplier.jailCharacter=old;clock=0
task.wait=function(t) clock+=t;tbl365[1]=false end
assert(not rotSupplier.recoverJail() and rotSupplier.jailCharacter==old)

-- Start the clock on the jail event, not when the worker gets around to recovery.
for _,delay in {0,5,20} do
 local firstReset
 clock=10;jail=true;LocalPlayer24.Character=old;rotSupplier.jailCharacter=nil
 rotSupplier.settings.jailResetDelay=delay
 rotSupplier.jailBlocked(old)
 clock=10+math.min(delay,2);jail=false;tbl365[1]=true
 task.wait=function(t) clock+=t end
 sResult10.kill=function() firstReset=clock;tbl365[1]=false end
 assert(not rotSupplier.recoverJail())
 assert(firstReset>=10+delay and firstReset<10+delay+0.11,"reset must honor the configured wait from the jail event")
end
''')

    def test_supplier_flight_cancels_when_jail_arrives_during_tween(self):
        move=self.part('        local fn677 = function(', '        local fn678 = function(')
        self.run_luau(VEC+r'''
local tbl365={true};local blocked=false;local cancelled=0;local destroyed=0;local disconnected=0
local rotSupplier={jailBlocked=function() return blocked end}
local task={wait=function() blocked=true end}
local sResult10={awaitPlaced=function() return true end,root=function() return {Position=Vector3.new(0,0,0)} end}
local fn675=function() return 3 end;local fn672=function() end;local num406=100
local TweenInfo={new=function() return {} end};local Enum={EasingStyle={Linear=1}}
local CFrame={new=function(p) return p end}
local v1343={Create=function()
 return {Completed={Connect=function() return {Disconnect=function() disconnected+=1 end} end},
 Play=function() end,Cancel=function() cancelled+=1 end,Destroy=function() destroyed+=1 end}
end}
'''+move+r'''
assert(fn677(Vector3.new(10,0,0),100)==false)
assert(cancelled==1 and destroyed==1 and disconnected==1)
''')


    def test_khei_inn_requires_supported_clear_floor_beside_keeper(self):
        safe=self.part('      tbl252.safeInnPosition = function(', '      local fn486 = function(')
        self.run_luau(VEC+r'''
local tbl252={};local root={Size=Vector3.new(2,2,1)};local hum={HipHeight=0}
local character={FindFirstChild=function() return root end,FindFirstChildOfClass=function() return hum end}
local keeper={Position=Vector3.new(0,3,0)}
local RaycastParams={new=function() return {} end};local OverlapParams={new=function() return {} end}
local Enum={RaycastFilterType={Exclude=1}};local CFrame={new=function(p) return {Position=p} end}
local mode="floor";local checks=0
local v917={FindFirstChild=function() return {} end,Raycast=function(_,position,direction,params)
 assert(params.RespectCanCollide and #params.FilterDescendantsInstances==3);checks+=1
 if mode=="missing" or (mode=="ledge" and direction.Y==-4) then return nil end
 return {Normal=Vector3.new(0,1,0),Position=Vector3.new(position.X,0,position.Z)}
end,GetPartBoundsInBox=function(_,frame,size,params)
 assert(frame.Position.Y>size.Y/2 and params.RespectCanCollide)
 return mode=="wall" and {{CanCollide=true}} or {{CanCollide=false}}
end}
'''+safe+r'''
local point=tbl252.safeInnPosition(character,keeper)
assert(point and point.Y==3.15 and math.abs(point.X)>=3.5 and checks==5)
for _,value in {"missing","ledge","wall"} do
 mode=value;checks=0
 assert(tbl252.safeInnPosition(character,keeper)==nil,"never choose an unsupported or obstructed landing: "..value)
 assert(checks<=120,"floor search must remain bounded")
end
''')

    def test_khei_inn_hold_survives_dialogue_and_cleans_on_error_without_reset(self):
        release=self.part('      local fn486 = function(a1693)', '      tbl252.waitSettled = function(')
        inn=self.part('      local fn487 = function()', '      return tbl252\n')
        self.run_luau(VEC+r'''
Vector3.zero=Vector3.new(0,0,0)
local CFrame={new=function(p) return {Position=p} end}
local Enum={HumanoidStateType={Freefall=5}}
local connected=false;local connectCount=0;local step;local protections=0;local restored=0;local fail=false;local waits=0;local running=true;local cancel=false
local root={Parent=true,Position=Vector3.new(0,20,0)}
local head={Name="Head",CanCollide=true,IsA=function() return true end}
local hum={Health=100,SetStateEnabled=function(_,state,enabled)
 assert(state==5 and enabled and root.AssemblyLinearVelocity.Magnitude==0)
end}
local character={FindFirstChild=function() return root end,FindFirstChildOfClass=function() return hum end,GetDescendants=function() return {head} end}
local gui={FindFirstChild=function() return {FindFirstChild=function() return {Visible=true} end} end}
local LocalPlayer18={Character=character,FindFirstChildOfClass=function() return gui end}
local keeperRoot={Parent=true,Position=Vector3.new(0,3,0),CFrame={}}
local keeper={Name="Ria",FindFirstChild=function() return keeperRoot end,FindFirstChildWhichIsA=function() return {} end}
local landing=Vector3.new(3.5,3.15,0);local available=true
local tbl252={canonicalInn=function(name) return name end,innKeeper=function() return keeper end,INN_ANCHORS={},
 safeInnPosition=function() return available and landing or nil end}
local tbl256={Ria="A room, please."};local fn484=function() return true end
local sResult6={root=function() return root end,kill=function() error("Khei spawn must never reset") end}
local remote={FireServer=function() end,OnClientEvent={Wait=function() end}}
local eResult6={getServerValue=function() return 3 end,getRemote=function() return remote end}
local v917={};local v919={HasTag=function() return false end}
local v918={RenderStepped={Connect=function(_,fn)
 assert(not connected);connected=true;connectCount+=1;step=fn
 return {Disconnect=function() connected=false end}
end}}
local __NATIVE={[103]=function() return function()
 head.CanCollide=false;root.AssemblyLinearVelocity=Vector3.new(0,-100,0)
end end}
local uResult3={lift=function() return function() restored+=1 end end}
local fireclickdetector_3=function() end
local task={spawn=function(fn) fn() end,wait=function(dt)
 waits+=1;assert(connected,"inn hold must remain connected through dialogue waits")
 step()
 assert(root.CFrame.Position==landing and root.AssemblyLinearVelocity.Magnitude==0 and not head.CanCollide)
 if fail then error("simulated dialogue interruption") end
 if cancel then running=false end
 return dt or 1/15
end}
'''+release+inn+r'''
local opts={safeLanding=true,breakJoints=false,protectFall=function() protections+=1 end}
assert(tbl252.setInn("Cavern",opts))
assert(waits==2 and not connected and head.CanCollide and restored==1 and protections>=4)
assert(opts.releaseInnHold==nil,"cleanup state must not leak into caller options")
fail=true
assert(not pcall(tbl252.setInn,"Cavern",opts))
assert(not connected and head.CanCollide and restored==2,"errors must restore collision and FPS lift")
fail=false;available=false;local before=connectCount
assert(not tbl252.setInn("Cavern",opts) and connectCount==before and restored==3)
available=true;cancel=true;opts.shouldRun=function() return running end
assert(not tbl252.setInn("Cavern",opts) and not connected and head.CanCollide and restored==4,"safety Stop during inn dialogue must release hold without resetting")
''')

    def test_shrieker_horizontal_displacement_tries_another_safe_side_after_stalled_step(self):
        attack=self.part('        __L3.bladeAttack=function(', '        a1723.Maid:Give(function() if __L3.bladeCombatCleanup')
        self.run_luau(VEC+r'''
local clock=0;local os={clock=function() return clock end};local tbl303={true};local hits=0;local attempts={}
local anchor=Vector3.new(0,0,0);local root={Parent=true,Position=Vector3.new(5,6,0)}
local hum={Parent=true,Health=100,AutoRotate=true,MoveTo=function(_,position)
 if (position-root.Position).Magnitude<0.1 then return end
 assert(math.abs(position.X)<=3.5 and math.abs(position.Z)<=7 and position.Y==0)
 if root.Position.Y>4 then
  assert(Vector3.new(position.X-root.Position.X,0,position.Z-root.Position.Z).Magnitude>=2)
  table.insert(attempts,position)
  if #attempts==1 then return end -- First side is blocked by the mob pile.
 end
 root.Position=position
end}
local character={FindFirstChild=function() return root end,FindFirstChildOfClass=function() return hum end}
local LocalPlayer21={Character=character}
local __L3={bladeFarmAssigned="shriekers",bladeCombatMode="unlock",bladeAimLabel={SetText=function() end},
 bladeCellBounds=function() return {},anchor,Vector3.new(0,0,1) end,
 bladeInCell=function(p) return math.abs(p.X)<=3.5 and math.abs(p.Z)<=7 end,
 bladeValue=function(_,fallback) return fallback end,
 bladeAimPlan=function(_,current) return {count=1,position=current,direction=Vector3.new(0,0,1)} end,
 bladePlainPunch=function() hits+=1;return true end,
 bladeFullHP=function() error("do not restart the full-HP entry gate during recovery") end}
local fn536=function() end;local fn576=function() return false end
local RaycastParams={new=function() return {} end};local Enum={RaycastFilterType={Exclude=true}}
local v966={FindFirstChild=function() end,Raycast=function(_,position,direction)
 if direction.Y==-9 then return {Position=Vector3.new(position.X,0,position.Z),Normal=Vector3.new(0,1,0)} end
end}
local CFrame={lookAt=function() return {} end}
local task={wait=function(dt) clock+=dt;assert(clock<10,"farm must recover instead of retrying one blocked point forever") end}
'''+attack+r'''
__L3.bladeAttack(function() return hits==3 end,function() return {} end,{})
assert(#attempts==2 and (attempts[1]-attempts[2]).Magnitude>0.4)
assert(hits==3 and hum.AutoRotate and __L3.bladeCombatCleanup==nil)
''')

    def test_rot_identifies_actual_carried_victim_and_waits_on_ambiguity(self):
        identity=self.part('        rotDelivery.activeMarker=function(', '        local rotWalkStatus =')
        self.run_luau(VEC+r'''
local clock=0;local os={clock=function() return clock end};local grabbing=false;local sent=0;local recorded
local typeof=function(v) return type(v)=="table" and v.instance and "Instance" or type(v) end
local function marker(kind,value) return {Value=value,IsA=function(_,name) return name==kind end} end
local function makeCharacter(x)
 local c={Parent=true,instance=true,children={},joints={},IsDescendantOf=function() return false end}
 c.root={instance=true,Position=Vector3.new(x,0,0),IsDescendantOf=function(_,parent) return parent==c end}
 c.FindFirstChild=function(_,name) return name=="HumanoidRootPart" and c.root or c.children[name] end
 c.GetDescendants=function() return c.joints end
 return c
end
local own=makeCharacter(0);local wanted=makeCharacter(2);local actual=makeCharacter(3);local other=makeCharacter(4)
local players={}
for _,c in {own,wanted,actual,other} do table.insert(players,{Character=c,Parent=true,instance=true,IsDescendantOf=function() return false end}) end
local LocalPlayer24=players[1];LocalPlayer24.GetNetworkPing=function() return 0.4 end
local getResult26={GetPlayers=function() return players end}
local rotDelivery={begin=function(character,fromPickup) assert(fromPickup);recorded=character;return {} end}
local fn697=function() return true end;local fn699=function() return grabbing end
local v1345={HasTag=function(_,_,tag) return tag=="Unconscious" end}
local MResult={distanceTo=function() return 3 end}
other.children.Carried=marker("BoolValue",true)
local fn700=function() return {FireServer=function()
 sent+=1;grabbing=true
 own.children.Grabbing=marker("ObjectValue",actual)
 actual.children.Carried=marker("BoolValue",true)
end} end
local task={wait=function(dt) clock+=dt;assert(clock<10) end}
'''+identity+r'''
assert(fn702(players[2]) and recorded==actual and rotCarriedCharacter==actual and sent==1,"no-argument Carry can select a different alt")
own.children.Grabbing=marker("BoolValue",true)
assert(rotDelivery.identify()==actual,"ignore accounts already carried before this attempt")
wanted.children.Carried=marker("BoolValue",true)
assert(rotDelivery.identify()==nil,"two new nearby Carried markers are ambiguous")
own.joints={{IsA=function(_,name) return name=="WeldConstraint" end,Part0=own.root,Part1=actual.root}}
assert(rotDelivery.identify()==actual,"the attachment resolves ambiguous nearby markers")
own.joints={};actual.children.Carried=marker("ObjectValue",own.root)
assert(rotDelivery.identify()==actual,"a victim's object marker can identify its carrier")
-- Grabbing may replicate before identity. Never toggle Carry again while waiting.
actual.children.Carried=nil;wanted.children.Carried=nil;other.children.Carried=nil;own.children.Grabbing=nil
grabbing=false;recorded=nil;sent=0;clock=0
fn700=function() return {FireServer=function() sent+=1;grabbing=true;own.children.Grabbing=marker("BoolValue",true) end} end
task.wait=function(dt)
 clock+=dt
 if clock>=0.4 then actual.children.Carried=marker("BoolValue",true) end
 assert(clock<2)
end
assert(fn702(players[2]) and sent==1 and recorded==actual and clock>=0.4)
''')

    def test_rot_preserves_acknowledged_delivery_until_jail_arrives_after_timeout(self):
        counter=self.part('        local rotQueueOnCount\n', '        local Maid9 = a1849.Maid')
        ledger=self.part('        rotDelivery.closeDialogue=function(', '        local fn703 = function(')
        self.run_luau('local FResult3={inDialogue=function() return false end,requestClose=function() end}\n'+r'''
local clock=0;local os={clock=function() return clock end};local character={Parent=true};local player={Character=character}
local fn697=function() return true end;local fn699=function() return false end
local fn692=function() end;local v1346=0;local saved=0;local qResult4={set=function(_,count) saved=count end}
local getResult26={GetPlayerFromCharacter=function() return player end}
local v1345={HasTag=function(_,c) assert(c==character);return clock>=17 end}
local rotWalkStatus={SetText=function() end};local rotCarriedCharacter=character
local task={wait=function(dt) clock+=dt;assert(clock<25) end}
'''+counter+ledger+r'''
local tx=rotDelivery.begin(character,true);tx.dialogueSucceeded=true
assert(not rotDelivery.await(tx) and rotDelivery.pending==tx and v1346==0)
assert(rotDelivery.await(tx) and v1346==1 and saved==1 and clock>=17.1)
assert(rotDelivery.pending==nil and rotCarriedCharacter==nil)
assert(not rotDelivery.await(tx) and v1346==1,"late events must not double count the delivery")
''')


    def test_shrieker_m1_continues_above_pile_for_sword_plain_and_mana_without_descending(self):
        aim=self.part('        __L3.bladeConeCount=function(', '        __L3.bladeAttack=function(')
        attack=self.part('        __L3.bladeAttack=function(', '        a1723.Maid:Give(function() if __L3.bladeCombatCleanup')
        self.run_luau(VEC+r'''
local clock=0;local os={clock=function() return clock end};local tbl303={true};local hits=0
local anchor=Vector3.new(0,0,0);local root={Parent=true,Position=anchor}
local hum={Parent=true,Health=100,AutoRotate=true,MoveTo=function(_,position)
 assert((position-root.Position).Magnitude<0.01,"climbing a mob must not trigger a walk to the floor")
end}
local character={FindFirstChild=function() return root end,FindFirstChildOfClass=function() return hum end}
local LocalPlayer21={Character=character}
local __L3={bladeFarmAssigned="shriekers",bladeAimLabel={SetText=function() end},
 bladeCellBounds=function() return {},anchor,Vector3.new(0,0,1) end,
 bladeInCell=function() return true end,bladeValue=function(_,default) return default end,
 bladeFullHP=function() error("do not restart the entry gate") end}
local heights={5,8,12,15}
local function hit()
 hits+=1;root.Position=Vector3.new(0,heights[hits],0);return true
end
__L3.bladePlainPunch=function() assert(__L3.bladeCombatMode=="unlock");return hit() end
__L3.bladeManaPunch=function() assert(__L3.bladeCombatMode=="fist");return hit() end
local fn577=function() assert(__L3.bladeCombatMode=="sword");hit() end
local fn536=function() end;local fn576=function() return false end
local RaycastParams={new=function() return {} end};local Enum={RaycastFilterType={Exclude=true}}
local v966={FindFirstChild=function() end,Raycast=function(_,position,direction)
 if direction.Y==-9 then return {Position=Vector3.new(position.X,0,position.Z),Normal=Vector3.new(0,1,0)} end
end}
local CFrame={lookAt=function() return {} end}
local task={wait=function(dt) clock+=dt;assert(clock<10,"height must not stall the attack loop") end}
local targets={{Position=Vector3.new(0,0,3)}}
'''+aim+attack+r'''
for _,mode in {"sword","unlock","fist"} do
 hits=0;clock=0;root.Position=anchor;__L3.bladeCombatMode=mode
 __L3.bladeAttack(function() return hits==4 end,function() return targets end,{})
 assert(hits==4 and root.Position.Y==15 and hum.AutoRotate and __L3.bladeCombatCleanup==nil)
end
local above=Vector3.new(0,12,0);local direction=Vector3.new(0,0,1)
assert(__L3.bladeConeCount(above,direction,targets,8,math.rad(55))==1)
assert(__L3.bladeConeCount(above,direction,{{Position=Vector3.new(0,0,20)}},8,math.rad(55))==0,"horizontal range still applies")
local blocked=__L3.bladeAimPlan(anchor,above,direction,targets,{},function() return false end,function() return false end)
assert(blocked.count==0,"height tolerance must not bypass a wall")
''')

    def test_rot_dialogue_close_retries_nonblocking_and_blocks_pickup_until_server_closes(self):
        request=self.part('      tbl241.requestClose = function(', '      tbl241.close = function(')
        close=self.part('        rotDelivery.closeDialogue=function()', '        rotDelivery.begin=function(')
        collect=self.part('        local function rotCollectSelected()', '        local rotWalkElapsed =')
        self.run_luau(r'''
local clock=0;local os={clock=function() return clock end};local tick=function() return clock end
local inside=true;local sends={};local scans=0;local running=true
local remote={FireServer=function(_,data) assert(data.exit);table.insert(sends,clock) end}
local v846=remote;local eResult5={};local tbl241={inDialogue=function() return inside end}
local FResult3=tbl241;local rotDelivery={}
local rotWalkStatus={SetText=function() end}
local task={wait=function() error("closing must not sleep or start another worker") end}
local fn699=function() return false end;local fn697=function() return running end;local fn670=function() return true end
local queueRoster=function() scans+=1;return {} end;local fn698=function() return {} end
local a1849={State={}};local rotQueueEntry
'''+request+close+collect+r'''
-- The first exit was lost; server replication takes 1.4 seconds. No pickup/queue scan during that time.
for i=0,20 do clock=i/15;assert(rotCollectSelected()==false and scans==0) end
assert(#sends==3 and sends[1]==0 and sends[2]>=0.5 and sends[3]>=1)
inside=false;clock=1.4;rotCollectSelected()
assert(scans==1 and #sends==3,"resume selection immediately when the old dialogue actually closes")
''')

    def test_rot_worker_serializes_yielding_refresh_recovers_errors_and_obeys_stop(self):
        worker=self.part('        local rotWalkElapsed = 0', '        rotSupplier.stop=function()')
        self.run_luau(r'''
local clock=0;local os={clock=function() return clock end};local enabled=true;local heartbeat
local tbl367={false};local rotWalkBusy=false;local threads={};local refreshes=0;local batches=0
local fn697=function() return enabled end;local fn670=function() return true end
local a1849={Maid={Give=function() end}};local v1342={Heartbeat={Connect=function(_,fn) heartbeat=fn end}}
local task={spawn=function(fn)
 local co=coroutine.create(fn);table.insert(threads,co)
 local ok,err=coroutine.resume(co);assert(ok,err)
end}
local rotRefreshPlayers=function() refreshes+=1;coroutine.yield() end
local fail=false;local rotCollectBatch=function() batches+=1;if fail then error("temporary carry error") end end
local messages=0;local fn672=function() messages+=1;return true end;local warn=function() end
local rotWalkStatus={SetText=function() end}
'''+worker+r'''
heartbeat(0.1);assert(rotWalkBusy and refreshes==1 and #threads==1)
for i=1,100 do heartbeat(0.1) end
assert(#threads==1 and batches==0,"a yielding list refresh must already own the carrier lock")
assert(coroutine.resume(threads[1]));assert(batches==1 and not rotWalkBusy)
fail=true;heartbeat(0.1);assert(batches==2 and messages==1 and not rotWalkBusy)
for i=1,14 do clock=i/15;heartbeat(1/15) end
assert(batches==2,"persistent errors cannot retry at frame rate")
clock=1.1;heartbeat(0.1);assert(rotWalkBusy and refreshes==2)
enabled=false;assert(coroutine.resume(threads[#threads]));assert(not rotWalkBusy and batches==2,"Stop during refresh prevents a pickup")
enabled=true;fail=false;heartbeat(0.1);assert(batches==3 and not rotWalkBusy)
''')

    def test_rot_roster_cache_bounds_reads_skips_absent_accounts_and_unlocks_after_error(self):
        roster=self.part('        local rotRosterCache=', '        local function queueJoin()')
        self.run_luau(r'''
local clock=0;local os={clock=function() return clock end};local scans=0;local reads=0
local rotQueueFolder="queue";local game={JobId="this"};local fail=false;local pause=false
local getResult26={GetPlayerByUserId=function(_,id) return (id==1 or id==2) and {} or nil end}
local MResult={sharedList=function()
 scans+=1;local files={"queue/1.json","C:\\queue\\2.json","junk.json"}
 for i=3,1002 do table.insert(files,"queue/"..i..".json") end
 return files
end,readJson=function(file)
 reads+=1;if fail then error("file temporarily unavailable") end
 if pause then pause=false;coroutine.yield() end
 local id=tonumber(file:match("(%d+)%.json$"))
 return {userId=id,jobId="this",state="waiting",at=100,joined=3-id}
end,sharedNow=function() return 100 end,sharedLease=function() return 8 end}
'''+roster+r'''
local first=queueRoster();assert(#first==2 and first[1].userId==2 and reads==2 and scans==1)
for i=1,20 do clock=i/100;assert(queueRoster()==first) end
assert(reads==2 and scans==1,"idle pickup polling must not rescan every file every frame")
clock=0.6;pause=true;local co=coroutine.create(queueRoster)
assert(coroutine.resume(co));assert(rotRosterCache.busy)
assert(queueRoster()==first and scans==2,"a scan that yields cannot spawn a parallel scan")
assert(coroutine.resume(co));assert(not rotRosterCache.busy and reads==4)
clock=1.2;fail=true;assert(not pcall(queueRoster));assert(not rotRosterCache.busy)
fail=false;local result=queueRoster();assert(#result==2 and not rotRosterCache.busy)
''')

    def test_rot_notifications_bound_repeated_and_alternating_errors(self):
        notices=self.part('        local rotNotice=', '        local v1348\n')
        self.run_luau(r'''
local clock=0;local os={clock=function() return clock end};local shown=0
local Library9={Notify=function() shown+=1 end}
'''+notices+r'''
for i=0,99 do clock=i/20;fn672("Officer missing") end
assert(shown==1,"a missing NPC must not create twenty notifications per second")
clock=5;assert(fn672("Officer missing") and shown==2)
for i=1,100 do clock=5+i/20;fn672("error "..i) end
assert(shown<=7,"different errors must also have a global rate bound")
local fields=0;for _ in rotNotice do fields+=1 end
assert(fields==2,"notification throttling must not retain an unbounded message history")
''')

    def test_dialogue_cancels_sleeping_callbacks_and_rot_success_does_not_leave_exit_tasks(self):
        request=self.part('      tbl241.requestClose = function(', '      tbl241.close = function(')
        run=self.part('      tbl241.run = function(', '      return tbl241\n')
        self.run_luau(r'''
local clock=0;local tick=function() return clock end;local jobs={};local connections={};local live=0
local sends=0;local clicks=0;local firstClick;local event={speaker="Trainer",msg="choose",choices={"Learn"}}
local copies=1;local inside=false
local function enqueue(fn)
 local co=coroutine.create(fn);table.insert(jobs,{co=co,at=clock})
end
local task={wait=function(dt) return coroutine.yield(math.max(dt or 1/15,1/15)) end}
local function advance(duration)
 local untilTime=clock+duration
 while clock<untilTime do
  clock+=1/60
  local ready={};for i=#jobs,1,-1 do if jobs[i].at<=clock then table.insert(ready,table.remove(jobs,i)) end end
  for _,job in ready do
   local ok,delay=coroutine.resume(job.co);assert(ok,delay)
   if coroutine.status(job.co)~="dead" then job.at=clock+(delay or 1/60);table.insert(jobs,job) end
  end
 end
end
local remote={IsA=function() return true end,FireServer=function() sends+=1 end}
remote.OnClientEvent={Connect=function(_,fn)
 local c={active=true,fn=fn};connections[#connections+1]=c;live+=1
 return {Disconnect=function() if c.active then c.active=false;live-=1 end end}
end}
local fireclickdetector_2=function()
 clicks+=1;firstClick=firstClick or clock;inside=true
 for _,c in connections do if c.active then
  for _=1,copies do local fn=c.fn;enqueue(function() fn(event) end) end
 end end
end
local detector={IsA=function() return true end};local fn463=function() return 0.4 end;local fn464=function() return true end
local sResult5={root=function() return nil end};local v843={};local v846;local eResult5={}
local v844={FindFirstChild=function() return {GetChildren=function() return {remote} end} end}
local tbl241={inDialogue=function() return inside end}
'''+request+run+r'''
local done=false;local started=clock
-- An answer callback sleeps while the main conversation is stopped and cleaned up.
enqueue(function()
 tbl241.run(detector,{"Learn"},{quietPeriod=0,openWait=0,holdPosition=false,answerDelay=1,
  shouldRun=function() return clock-started<0.3 end})
 done=true
end)
advance(0.6);assert(done and live==0 and #jobs>0,"the original callback is still sleeping after Disconnect")
inside=true -- A subsequent conversation is now open.
advance(1);assert(sends==0 and #jobs==0,"a callback from a finished run must not answer or close the next talk")
-- A burst of duplicate success replies closes immediately, with one rate-limited request and no sleeping exits.
event={speaker="Bounty Officer",msg="make the realm just a bit safer",choices={}};copies=100
inside=false;firstClick=nil;done=false;started=clock
local positive=false
enqueue(function()
 local a,b,c,d,e,result=tbl241.run(detector,{}, {quietPeriod=0,openWait=0,holdPosition=false,answerDelay=1,
  stopOnSuccess=true,successWhen={"make the realm just a bit safer"}})
 positive=result;done=true
end)
advance(0.35)
assert(done and positive and sends==1 and live==0 and #jobs==0)
assert(firstClick-started<0.15,"ROT must not add the legacy quiet delay before every delivery")
''')

    def test_resume_queue_is_prepared_once_before_teleport_supports_aliases_and_retries_failures(self):
        resume=self.part('      local flag35 = false\n', '      local num179 = 10')
        self.run_luau(r'''
local tbl208={shouldResume=function() return true end};local queued=0;local cleared=0;local connected=0;local disconnected=0;local callback
local game={JobId="source"};local Enum={TeleportState={Failed="failed"}}
local fn406=function() return "current loader" end
local queueonteleport;local clearteleportqueue=function() cleared+=1 end
local LocalPlayer14={OnTeleport={Connect=function(_,fn)
 connected+=1;callback=fn;return {Disconnect=function() disconnected+=1 end}
end}}
local v685;local v686;local reject=false
'''+resume+r'''
assert(not tbl208.canResume() and not tbl208.setupResume() and connected==0)
queueonteleport=function(code) assert(code=="current loader");queued+=1;return not reject end
assert(tbl208.canResume() and tbl208.setupResume() and connected==1,"missing API must not permanently latch setup as complete")
assert(tbl208.queueResume(true) and queued==1 and cleared==1,"prepare the loader before any teleport event")
callback("started");callback("inprogress")
assert(queued==1 and cleared==1,"teleport phases must not repeatedly clear/requeue the loader")
callback("failed");assert(tbl208.resumeQueuedJob==nil)
assert(tbl208.queueResume() and queued==2)
reject=true;assert(not tbl208.queueResume(true) and tbl208.resumeQueuedJob==nil)
reject=false;assert(tbl208.queueResume(true))
tbl208.teardown();assert(disconnected==1 and tbl208.resumeQueuedJob==nil)
assert(tbl208.setupResume() and connected==2)
''')

    def test_postwipe_rejoin_bypasses_stay_retries_failed_teleports_and_cleans_connections(self):
        rejoin=self.part('        local fn688 = function(afterWipe)', '        local fn689 = function()')
        self.run_luau(r'''
local clock=0;local os={clock=function() return clock end};local tbl365={true};local attempts=0;local prepares=0;local alive=0
local onTeleport;local onInitFailed;local due;local menus=0;local saved={}
local rotSupplier={status={SetText=function() end}};local Library9={Toggles={RotSupplierResume={Value=true}}}
local Options9={RotMaster={Value="Receiver"}};local qResult4={set=function(k,v) saved[k]=v end}
local a1849={State={bladeMenuInsteadOfLeave=function() error("post-wipe supplier restart must bypass the manual Stay menu") end}}
local DResult3={setupResume=function() end,queueResume=function(force) assert(force);prepares+=1;return true end}
local fn685=function() assert(prepares>0);menus+=1;return true end
local Enum={TeleportState={Failed="failed"}};local num416=3;local num415=1
local LocalPlayer24={OnTeleport={Connect=function(_,fn)
 onTeleport=fn;alive+=1;return {Disconnect=function() alive-=1 end}
end}}
local game={JobId="receiver-server",GetService=function(_,name)
 assert(name=="TeleportService")
 return {TeleportInitFailed={Connect=function(_,fn)
  onInitFailed=fn;alive+=1;return {Disconnect=function() alive-=1 end}
 end}}
end}
local eResult8={requestRemote=function(name)
 assert(name=="JoinPublicServer")
 return {FireServer=function(_,job)
  attempts+=1;assert(job=="receiver-server" and prepares==attempts)
  assert(saved.rotbot_active=="true" and saved.rotbot_target=="Receiver")
  due=clock+0.3;onTeleport("started")
 end}
end}
local task={wait=function(dt)
 clock+=dt
 if due and clock>=due then
  due=nil
  if attempts==1 then onTeleport("failed")
  elseif attempts==2 then onInitFailed(LocalPlayer24)
  else game.JobId="replacement-vm" end
 end
 assert(clock<10,"failures must be retried without treating Started as a completed teleport")
end}
'''+rejoin+r'''
assert(fn688(true) and attempts==3 and prepares==3 and menus==1 and alive==0 and rotSupplier.rejoining)
''')

    def test_postwipe_rejoin_requires_resume_queue_and_stop_cancels_started_teleport_wait(self):
        rejoin=self.part('        local fn688 = function(afterWipe)', '        local fn689 = function()')
        self.run_luau(r'''
local clock=0;local os={clock=function() return clock end};local tbl365={true};local attempts=0;local alive=0;local queues=0;local ready=false
local rotSupplier={status={SetText=function() end}};local Library9={Toggles={RotSupplierResume={Value=true}}}
local Options9={};local qResult4={set=function() end};local a1849={State={}}
local DResult3={setupResume=function() end,queueResume=function() queues+=1;return ready,"unavailable" end}
local fn685=function() return true end
local Enum={TeleportState={Failed="failed"}};local num416=3;local num415=1;local onTeleport
local function connect(fn) alive+=1;return {Disconnect=function() alive-=1 end} end
local LocalPlayer24={OnTeleport={Connect=function(_,fn) onTeleport=fn;return connect(fn) end}}
local game={JobId="receiver-server",GetService=function() return {TeleportInitFailed={Connect=function(_,fn) return connect(fn) end}} end}
local eResult8={requestRemote=function() return {FireServer=function() attempts+=1;onTeleport("started") end} end}
local task={wait=function(dt) clock+=dt;tbl365[1]=false;rotSupplier.stopped=true end}
'''+rejoin+r'''
assert(not fn688(true) and attempts==0 and alive==0,"do not leave without a queued resume loader")
ready=true;assert(not fn688(true) and attempts==1 and alive==0 and not rotSupplier.rejoining)
assert(clock<1,"Stop must interrupt the extended Started wait")
-- If Started never completes and no failure event arrives, stay active and retry instead of declaring success.
clock=0;attempts=0;tbl365[1]=true;rotSupplier.stopped=false
task.wait=function(dt) clock+=dt;assert(clock<90) end
assert(not fn688(true) and attempts==3 and alive==0 and not rotSupplier.rejoining and clock>=75)
''')

    def test_postwipe_phase_waits_for_positive_lives_and_retries_rejoin_without_renova_idle(self):
        flow=self.part('        local fn694 = function()', '        local fn695 = function()')
        self.run_luau(r'''
local clock=0;local os={clock=function() return clock end};local tbl365={true};local lives=0;local wipes=0;local hops=0;local polls=0
local LocalPlayer24={Character={}}
local rotSupplier={jailCharacter={},status={SetText=function() end}}
local a1849={State={getServerValue=function() return lives end}}
local fn690=function() polls+=1;assert(polls==1,"after a failed rejoin, do not return to waiting for ROT at Renova");return "ferryman" end
local fn691=function() wipes+=1;lives=nil end
local fn688=function(afterWipe)
 assert(afterWipe and lives==3 and rotSupplier.jailCharacter==nil)
 hops+=1;return hops==3
end
local fn686=function() error("wipe restart must not wait for a master before Play") end
local sResult10={near=function() return false end};local vector328={}
local task={wait=function(dt)
 clock+=dt
 if clock>=40 then lives=3 end
 assert(clock<50)
end}
'''+flow+r'''
assert(fn694()=="teleporting" and wipes==1 and hops==3 and polls==1 and clock>=44)
-- Stop while the wipe is still unconfirmed cancels without another join.
clock=0;lives=0;polls=0;hops=0
rotSupplier.routeStage=nil
rotSupplier.stopped=false;tbl365[1]=true
task.wait=function(dt) clock+=dt;tbl365[1]=false end
fn694();assert(hops==0 and polls==1)
''')

    def test_supplier_local_wipe_restart_waits_for_healthy_new_character_outside_purgatory(self):
        helper=self.part('        rotSupplier.restartWipedHere=function(lives)', '        local fn694 = function()')
        self.run_luau(r'''
local clock=0;local os={clock=function() return clock end};local tbl365={true};local Library9={}
local a1849={State={}};local menu=false;local loading=false;local purgatory=false;local jailed=false
local root={Parent={}};local hum={Health=100}
local old={FindFirstChild=function() return root end,FindFirstChildOfClass=function() return hum end}
local new={FindFirstChild=old.FindFirstChild,FindFirstChildOfClass=old.FindFirstChildOfClass}
local LocalPlayer24={Character=old};local num417=99;local v1349=0;local v1346=16;local cleared=0;local removed=0
local rotSupplier={wipeCharacter=old,jailCharacter=old,jailAt=1,refreshCharacter=old,refreshPending={},
 refreshRequested=true,presenceMasterId=7,rejoining=true,routeStage="wipe",status={SetText=function() end}}
local vResult6={startMenu=function() return menu end}
local vector328={};local sResult10={onLoadingPad=function() return loading end,near=function(_,r) assert(r==150);return purgatory end,
 clearVeil=function() cleared+=1 end}
local v1345={HasTag=function(_,_,tag) assert(tag=="Jailed");return jailed end}
local qResult4={remove=function(key) assert(key=="rotbot_safety_stage");removed+=1 end}
'''+helper+r'''
assert(not rotSupplier.restartWipedHere(3),"positive Lives on the old character is not a respawn")
LocalPlayer24.Character=new
assert(not rotSupplier.restartWipedHere(nil) and not rotSupplier.restartWipedHere(0))
purgatory=true;assert(not rotSupplier.restartWipedHere(3));purgatory=false
loading=true;assert(not rotSupplier.restartWipedHere(3));loading=false
menu=true;assert(not rotSupplier.restartWipedHere(3));menu=false
jailed=true;assert(not rotSupplier.restartWipedHere(3));jailed=false
hum.Health=0;assert(not rotSupplier.restartWipedHere(3));hum.Health=100
root.Parent=nil;assert(not rotSupplier.restartWipedHere(3));root.Parent={}
LocalPlayer24.Character=nil;assert(not rotSupplier.restartWipedHere(3));LocalPlayer24.Character=new
assert(not rotSupplier.restartWipedHere(3));clock=0.25
assert(not rotSupplier.restartWipedHere(3));loading=true;assert(not rotSupplier.restartWipedHere(3));loading=false
clock=1;assert(not rotSupplier.restartWipedHere(3),"interrupted readiness restarts the settling clock")
clock=1.5
tbl365[1]=false;assert(not rotSupplier.restartWipedHere(3));tbl365[1]=true
rotSupplier.stopped=true;assert(not rotSupplier.restartWipedHere(3));rotSupplier.stopped=false
Library9.Unloaded=true;assert(not rotSupplier.restartWipedHere(3));Library9.Unloaded=false
a1849.State.bladeManualMenu=true;assert(not rotSupplier.restartWipedHere(3));a1849.State.bladeManualMenu=false
assert(rotSupplier.restartWipedHere(3) and cleared==1 and removed==1)
assert(rotSupplier.routeStage=="Santorini" and not rotSupplier.rejoining and num417==0 and v1349==nil)
assert(not rotSupplier.jailCharacter and not rotSupplier.jailAt and not rotSupplier.refreshCharacter)
assert(not rotSupplier.refreshPending and not rotSupplier.refreshRequested and not rotSupplier.presenceMasterId)
assert(not rotSupplier.wipeCharacter and not rotSupplier.wipeReadyCharacter and not rotSupplier.wipeReadyAt)
assert(v1346==16,"the cumulative ROT count is preserved")
''')

    def test_supplier_local_wipe_restarts_full_route_serially_without_resume_or_rejoin(self):
        flow=self.part('        rotSupplier.restartWipedHere=function(lives)', '        local fn696 = function()')
        self.run_luau(r'''
local clock=0;local os={clock=function() return clock end};local tbl365={true}
local lives=0;local wipes=0;local collections=0;local wipeAt=0;local spawned=false;local purgatory=true;local loading=false
local events={};local root={Parent={}};local hum={Health=100}
local function character() return {FindFirstChild=function() return root end,FindFirstChildOfClass=function() return hum end} end
local LocalPlayer24={Character=character()};local num417=0;local v1349
local rotSupplier={routeStage="collect",settings={restartWithoutRejoin=true},status={SetText=function() end}}
local Library9={Toggles={RotSupplierResume={Value=false}}}
local a1849={State={getServerValue=function() return lives end}}
local vResult6={startMenu=function() return false end};local v1345={HasTag=function() return false end}
local sResult10={onLoadingPad=function() return loading end,near=function() return purgatory end,clearVeil=function() end}
local qResult4={remove=function() end};local vector328={};local tbl362={};local tbl363={};local vector326={}
local fn688=function() error("local cycle must not call the rejoin or queue-resume path") end
local fn686=function() error("local cycle must not go to menu") end
local fn690=function()
 collections+=1
 if collections>2 then tbl365[1]=false;return end
 lives=0;purgatory=true;return "ferryman"
end
local fn691=function() wipes+=1;wipeAt=clock;spawned=false;lives=3 end
local fn682=function(name) table.insert(events,name);assert(not purgatory and not loading);return true end
local fn679=function(_,name) table.insert(events,name);return true end
local fn681=function() table.insert(events,"reset") end
local fn683=function() table.insert(events,"travel") end
local fn672=function() error("unexpected failed route") end
local task={wait=function(dt)
 clock+=dt;assert(clock<10,"the cycle must not get stuck")
 local elapsed=clock-wipeAt
 if elapsed>=0.5 and not spawned then LocalPlayer24.Character=character();spawned=true end
 purgatory=elapsed<1;loading=elapsed>=1 and elapsed<1.5
end}
'''+flow+r'''
fn695()
assert(wipes==2 and collections==3)
assert(table.concat(events,",")=="Santorini,Brom,reset,travel,Fir,Renova,Santorini,Brom,reset,travel,Fir,Renova")
-- Stop while the new character is still in purgatory must leave the pending wipe loop.
tbl365[1]=true;rotSupplier.routeStage="collect";collections=0
task.wait=function(dt) clock+=dt;rotSupplier.stopped=true;tbl365[1]=false end
assert(fn694()==nil and wipes==3 and rotSupplier.routeStage=="wipe")
''')

    def test_supplier_restart_without_rejoin_checkbox_defaults_off_and_persists(self):
        save=self.part('        rotSupplier.saveSettings=function()', '        local fn670 = function()')
        control=self.part('        rotBotTab:AddToggle("RotSupplierRestartWithoutRejoin"', '        rotBotTab:AddSlider("RotProximity"')
        self.run_luau(r'''
local saved;local writes=0;local spec
local Library9={Toggles={RotSupplierResume={Value=false}}};local Options9={RotSupplierStopKey={Value="K"}}
local rotSupplier={settings={jailResetDelay=5,proximity=80}}
local qResult4={setJSON=function(key,value) assert(key=="blade23_rot_supplier");saved=table.clone(value);writes+=1 end}
local rotBotTab={AddToggle=function(_,name,value) assert(name=="RotSupplierRestartWithoutRejoin");spec=value end}
'''+save+control+r'''
assert(spec.Default==false)
spec.Callback(true)
assert(writes==1 and saved.restartWithoutRejoin==true and saved.jailResetDelay==5 and saved.proximity==80)
assert(saved.resume==false and saved.stopKey=="K")
rotSupplier.settings=table.clone(saved)
'''+control+r'''
assert(spec.Default==true,"saved preference must restore the checkbox")
spec.Callback(false);assert(writes==2 and saved.restartWithoutRejoin==false)
''')

    def test_supplier_resume_plays_then_restarts_full_route_and_propagates_teleport_exit(self):
        play=self.part('        rotSupplier.ensurePlaying=function()', '        local fn687 = function(')
        route=self.part('        local fn695 = function()', '        local fn696 = function()')
        self.run_luau(r'''
local clock=0;local os={clock=function() return clock end};local tbl365={true};local menu=true;local clicks=0;local events={}
local a1849={State={}};local rotSupplier={applyRendering=function() end,status={SetText=function() end}}
local sResult10={root=function() return clock>=1.5 and {} or nil end}
local vResult6={startMenu=function() return menu end,clickPlay=function() clicks+=1 end}
local task={wait=function(dt) clock+=dt;if clock>=1 then menu=nil end;assert(clock<5) end}
local fn682=function(name)
 assert(not menu and clock>=1.5);table.insert(events,name);assert(#events<=7,"a pending teleport must leave the old route loop")
 return true
end
local fn679=function(points,name) table.insert(events,name);return true end
local fn681=function() table.insert(events,"reset") end
local fn683=function() table.insert(events,"travel") end
local fn694=function() table.insert(events,"rot");return "teleporting" end
local fn672=function() error("unexpected route failure") end
local tbl362={};local tbl363={};local vector326={}
'''+play+route+r'''
assert(rotSupplier.ensurePlaying() and clicks>=2 and clock>=1.5)
fn695()
assert(table.concat(events,",")=="Santorini,Brom,reset,travel,Fir,Renova,rot")
''')

    def test_supplier_life_refresh_requires_proximity_skips_carry_and_confirms_real_loss(self):
        helper=self.part('        rotSupplier.refreshLife=function(', '        local fn690 = function()')
        self.run_luau(VEC+r'''
local clock=0;local os={clock=function() return clock end};local lives=3;local danger=false;local held=false;local jailed=false
local kills=0;local root={Position=Vector3.new(0,0,0)};local hum={Health=100};local status
local character={FindFirstChild=function(_,name) if name=="HumanoidRootPart" then return root end;if name=="Carried" then return held end end,
 FindFirstChildOfClass=function() return hum end}
local LocalPlayer24={Character=character};local Library9={};local tbl365={true};local carrier=false
local fn670=function() return carrier end
local rotSupplier={settings={refreshLife=true,refreshSeconds=30},receiverPoint=Vector3.new(0,0,0),status={SetText=function(_,text) status=text end}}
local a1849={State={getServerValue=function() return lives end,fireFall=function() error("life refresh must use force reset, not fall damage") end}}
local v1345={HasTag=function(_,_,tag) return tag=="Danger" and danger or tag=="Jailed" and jailed end}
local sResult10={clearVeil=function() end,kill=function() kills+=1 end}
'''+helper+r'''
assert(not rotSupplier.refreshLife(false));clock=31
assert(rotSupplier.refreshLife(false) and kills==1,"force reset must not wait for a Danger tag")
assert(not status:find("confirmada",1,true),"request is not proof of life loss")
for i=1,20 do clock+=0.1;assert(rotSupplier.refreshLife(true)) end
assert(kills==1,"do not spam requests every frame or on repeated button clicks")
clock=34.1;assert(rotSupplier.refreshLife(false) and kills==2,"retry a live, unchanged character after a lagged/ignored request")
hum.Health=0;clock=50;assert(rotSupplier.refreshLife(false) and kills==2,"never retry after death")
hum.Health=100;lives=2;assert(rotSupplier.refreshLife(false) and kills==2 and rotSupplier.refreshPending.confirmed)
assert(status:find("confirmada",1,true))
clock=100;assert(rotSupplier.refreshLife(true) and kills==2,"confirmed loss must not trigger a second reset")
local newCharacter={FindFirstChild=character.FindFirstChild,FindFirstChildOfClass=character.FindFirstChildOfClass}
LocalPlayer24.Character=newCharacter;assert(not rotSupplier.refreshLife(false) and not rotSupplier.refreshPending,"respawn restarts the wait timer")
danger=true;held=true;assert(not rotSupplier.refreshLife(true) and kills==2)
held=false;jailed=true;assert(not rotSupplier.refreshLife(true) and kills==2)
jailed=false;root.Position=Vector3.new(100,0,0);assert(not rotSupplier.refreshLife(true) and kills==2)
root.Position=Vector3.new(0,0,0);assert(rotSupplier.refreshLife(true) and kills==3,"manual action uses force reset in combat too")
Library9.Unloaded=true;assert(not rotSupplier.refreshLife(true) and kills==3)
''')

    def test_supplier_force_reset_tolerates_missing_lives_and_retries_errors_but_obeys_stop(self):
        helper=self.part('        rotSupplier.refreshLife=function(', '        local fn690 = function()')
        self.run_luau(VEC+r'''
local clock=0;local os={clock=function() return clock end};local lives;local kills=0;local carrier=false
local root={Position=Vector3.zero or Vector3.new(0,0,0)};local hum={Health=100}
local LocalPlayer24={Character={FindFirstChild=function(_,key) if key=="HumanoidRootPart" then return root end end,FindFirstChildOfClass=function() return hum end}}
local Library9={};local tbl365={true};local fn670=function() return carrier end
local rotSupplier={settings={refreshLife=false,refreshSeconds=30},receiverPoint=root.Position,status={SetText=function() end}}
local a1849={State={getServerValue=function() return lives end}}
local v1345={HasTag=function(_,_,tag) assert(tag~="Danger","Danger is not a prerequisite");return false end}
local sResult10={clearVeil=function() end,kill=function() kills+=1;if kills==1 then error("temporary executor error") end end}
'''+helper+r'''
assert(not rotSupplier.refreshLife(false) and kills==0)
assert(rotSupplier.refreshLife(true) and kills==1,"missing Lives must not silently disable the manual action")
clock=2;assert(rotSupplier.refreshLife(false) and kills==1)
clock=3;assert(rotSupplier.refreshLife(false) and kills==2,"a failed request remains retryable")
clock=6;a1849.State.bladeManualMenu=true;assert(not rotSupplier.refreshLife(true) and kills==2)
a1849.State.bladeManualMenu=false;rotSupplier.stopped=true;assert(not rotSupplier.refreshLife(true) and kills==2)
rotSupplier.stopped=false;tbl365[1]=false;assert(not rotSupplier.refreshLife(true) and kills==2)
tbl365[1]=true;carrier=true;assert(not rotSupplier.refreshLife(true) and kills==2)
carrier=false;lives=0;assert(not rotSupplier.refreshLife(true) and kills==2,"a wiped account follows the existing wipe path")
''')

    def test_force_reset_falls_back_on_failed_or_ignored_signal_without_targeting_new_character(self):
        helper=self.part('      local resetCharacter, resetAt', '      tbl145.onLoadingPad = function()')
        self.run_luau(VEC+r'''
local clock=0;local os={clock=function() return clock end};local signals=0;local joints=0;local behavior="throw"
local hum={Health=100};local failJoints=false
local function newCharacter()
 return {FindFirstChildOfClass=function() return hum end,BreakJoints=function() joints+=1;if failJoints then error("unsupported") end end}
end
local LocalPlayer8={Character=newCharacter(),Kill={}}
local replicatesignal_=function(signal)
 assert(signal==LocalPlayer8.Kill);signals+=1
 if behavior=="throw" then error("executor failure") end
 if behavior=="false" then return false end
end
'''+helper+r'''
assert(tbl145.kill() and signals==1 and joints==1,"signal exceptions must reach BreakJoints")
behavior="false";assert(tbl145.kill() and joints==2,"an explicit false is a failed request")
behavior="ignored";assert(tbl145.kill() and joints==2)
clock=1;assert(tbl145.kill() and joints==2)
clock=3;assert(tbl145.kill() and joints==3,"the caller retry falls back if the same character is still alive")
LocalPlayer8.Character=newCharacter();clock=6
assert(tbl145.kill() and joints==3,"a new character gets a fresh signal attempt")
hum.Health=0;clock=10;local before=signals
assert(tbl145.kill() and signals==before and joints==3,"never repeat reset on a dead character")
hum.Health=100;replicatesignal_=nil;assert(tbl145.kill() and joints==4)
failJoints=true;local ok,why=tbl145.kill();assert(not ok and why:find("unsupported",1,true))
LocalPlayer8.Character=nil;assert(not tbl145.kill())
''')

    def test_supplier_self_wipe_waits_for_danger_respawn_and_each_confirmed_life_loss(self):
        helper=self.part('        rotSupplier.refreshLife=function(', '        local fn690 = function()')
        flow=self.part('        local fn694 = function()', '        local fn695 = function()')
        self.run_luau(VEC+r'''
local clock=0;local os={clock=function() return clock end};local lives=3;local danger=false;local damage=0;local kills=0
local held=false;local loading=false;local menu=false;local status
local root={Position=Vector3.new(100,0,0)};local hum={Health=100}
local function newCharacter()
 return {FindFirstChild=function(_,key) if key=="HumanoidRootPart" then return root end;if key=="Carried" then return held end end,
 FindFirstChildOfClass=function() return hum end}
end
local LocalPlayer24={Character=newCharacter()};local Library9={};local tbl365={true};local fn670=function() return false end
local rotSupplier={routeStage="collect",settings={refreshLife=false},receiverPoint=Vector3.new(0,0,0),status={SetText=function(_,value) status=value end}}
local a1849={State={getServerValue=function() return lives end,fireFall=function(amount) assert(amount==2);damage+=1;return true end}}
local v1345={HasTag=function(_,_,tag) return tag=="Danger" and danger end}
local vResult6={startMenu=function() return menu end}
local sResult10={onLoadingPad=function() return loading end,clearVeil=function() end,kill=function() assert(danger);kills+=1;return true end}
'''+helper+r'''
assert(rotSupplier.refreshLife("wipe") and damage==1 and kills==0)
for i=1,20 do clock+=0.05;assert(rotSupplier.refreshLife(false)) end
assert(damage==1 and kills==0,"wait for replicated Danger without spamming damage")
danger=true;assert(rotSupplier.refreshLife(false) and kills==1,"confirmed Danger should reset immediately")
hum.Health=0;clock=5;assert(rotSupplier.refreshLife(false) and kills==1)
-- A respawn can arrive before Lives; do not kill a second character on stale values.
LocalPlayer24.Character=newCharacter();hum.Health=100;danger=false;loading=true
assert(rotSupplier.refreshLife(false) and damage==1);loading=false
assert(rotSupplier.refreshLife(false) and damage==1 and kills==1)
clock=6;lives=2;assert(rotSupplier.refreshLife(false) and damage==2)
held=true;danger=true;assert(rotSupplier.refreshLife(false) and kills==1);held=false
assert(rotSupplier.refreshLife(false) and kills==2)
lives=1;assert(rotSupplier.refreshLife(false) and kills==2,"life update alone is not the next respawn")
LocalPlayer24.Character=newCharacter();danger=false
assert(rotSupplier.refreshLife(false) and damage==3)
danger=true;assert(rotSupplier.refreshLife(false) and kills==3)
lives=0;LocalPlayer24.Character=newCharacter();assert(rotSupplier.refreshLife(false) and kills==3)
local fn690=function() return "ferryman" end
local fn691=function() assert(rotSupplier.selfWipe==nil,"clear the explicit wipe before creating a new life");lives=3 end
local fn688=function() return true end;local fn686=function() error("unexpected menu") end
local task={wait=function() error("unexpected wait") end}
'''+flow+r'''
assert(fn694()=="teleporting" and rotSupplier.selfWipe==nil and kills==3)
''')

    def test_supplier_danger_failure_and_unconfirmed_wipe_are_bounded_and_reported(self):
        helper=self.part('        rotSupplier.refreshLife=function(', '        local fn690 = function()')
        stop=self.part('        rotSupplier.stop=function()', '        rotSupplier.applyRendering=function()')
        self.run_luau(VEC+r'''
local clock=0;local os={clock=function() return clock end};local danger=false;local lives=3;local damage=0;local kills=0;local status
local root={Position=Vector3.new(0,0,0)};local hum={Health=100}
local function newCharacter() return {FindFirstChild=function(_,key) if key=="HumanoidRootPart" then return root end end,FindFirstChildOfClass=function() return hum end} end
local LocalPlayer24={Character=newCharacter()};local tbl365={true};local fn670=function() return false end
local Library9={Toggles={}};local rotSupplier={routeStage="collect",settings={resetDanger=true},receiverPoint=root.Position,status={SetText=function(_,value) status=value end}}
local a1849={State={getServerValue=function() return lives end,fireFall=function() damage+=1;return false end}}
local v1345={HasTag=function(_,_,tag) return tag=="Danger" and danger end}
local vResult6={startMenu=function() return false end};local sResult10={onLoadingPad=function() return false end,
 clearVeil=function() end,kill=function() kills+=1;return false,"reset rejected" end}
local qResult4={remove=function() end};local queueLeave=function() end
'''+helper+stop+r'''
assert(rotSupplier.refreshLife("wipe") and damage==1 and kills==0 and status:find("indisponivel",1,true))
for i=1,5 do clock=i*3;assert(rotSupplier.refreshLife(false)) end
assert(damage==5 and kills==0 and not rotSupplier.selfWipe and not rotSupplier.refreshPending)
assert(status:find("Danger nao confirmado",1,true))
danger=true;assert(rotSupplier.refreshLife("wipe") and kills==1 and status:find("reset rejected",1,true))
LocalPlayer24.Character=newCharacter();clock=16
assert(rotSupplier.refreshLife(false) and kills==1)
clock=31;assert(rotSupplier.refreshLife(false) and kills==1 and not rotSupplier.selfWipe)
assert(status:find("respawn sem perda de vida",1,true))
assert(rotSupplier.refreshLife("wipe") and kills==2)
rotSupplier.stop();clock=35;assert(not rotSupplier.selfWipe and not rotSupplier.refreshPending)
assert(not rotSupplier.refreshLife(false) and kills==2)
rotSupplier.stopped=false;Library9.Unloaded=true;assert(not rotSupplier.refreshLife("wipe") and kills==2)
Library9.Unloaded=false;a1849.State.bladeManualMenu=true;assert(not rotSupplier.refreshLife("wipe") and kills==2)
a1849.State.bladeManualMenu=false;rotSupplier.routeStage="Brom";assert(not rotSupplier.refreshLife("wipe"))
rotSupplier.routeStage="collect";lives=nil;assert(not rotSupplier.refreshLife("wipe"))
''')

    def test_supplier_danger_option_is_saved_and_does_not_persist_wipe_actions(self):
        save=self.part('        rotSupplier.saveSettings=function()', '        local fn670 = function()')
        control=self.part('        rotBotTab:AddToggle("RotSupplierResetDanger"', '        rotBotTab:AddSlider("RotSupplierJailResetDelay"')
        self.run_luau(r'''
local saved;local spec;local rotSupplier={settings={jailResetDelay=5},selfWipe={deadline=180},refreshPending={}}
local Library9={Toggles={}};local Options9={}
local qResult4={setJSON=function(_,value) saved=table.clone(value) end}
local rotBotTab={AddToggle=function(_,name,value) assert(name=="RotSupplierResetDanger");spec=value end}
'''+save+control+r'''
assert(not spec.Default);spec.Callback(true)
assert(saved.resetDanger==true and saved.jailResetDelay==5 and not saved.selfWipe and not saved.refreshPending)
rotSupplier.settings=saved
'''+control+r'''
assert(spec.Default==true);spec.Callback(false);assert(saved.resetDanger==false)
''')

    def test_fire_fall_reports_request_failure_instead_of_success(self):
        helper=self.part('        a11260.State.fireFall = function(', '\n        end')+'\n        end\n'
        self.run_luau(r'''
local remote;local fail=true;local requests=0;local diagnostics=0
local fn1108=function() return remote end
local a11260={State={}};local LocalPlayer33={};local tick=function() return 1 end
local game={PlaceId=5208655184};local task={spawn=function() diagnostics+=1 end}
'''+helper+r'''
assert(not a11260.State.fireFall(2,"test") and diagnostics==0)
remote={FireServer=function(_,payload) assert(payload[2]==2);requests+=1;if fail then error("remote rejected") end end}
assert(not a11260.State.fireFall(2,"test") and requests==1 and diagnostics==0)
fail=false;assert(a11260.State.fireFall(2,"test") and requests==2)
a11260.State.rotSupplierNoFall=true
assert(not a11260.State.fireFall(2,"test") and requests==2,"preparation protection also rejects intentional damage before Desert 5")
a11260.State.rotSupplierNoFall=false
assert(a11260.State.fireFall(2,"test") and requests==3,"intentional damage remains available after the final spawn")
''')

    def test_rot_preparation_fall_guard_survives_expired_leases_respawn_and_bypass_windows(self):
        hook=self.part('          local fn381 = function(', '          v636 = hookfunction(')
        self.run_luau(r'''
local clock=0;local tick=function() return clock end;local typeof=type;local forwarded=0
local v636=function() forwarded+=1;return "sent" end
local a1544={State={rotSupplierNoFall=true,noFallUntil=8}}
local Toggles6={NoFall={Value=false}};local Options6={};local game={PlaceId=5208655184};local num163=3541987450
local remotes={};local handler={FindFirstChild=function(_,name) if name=="Remotes" then return remotes end end}
local function character() return {FindFirstChild=function(_,name) if name=="CharacterHandler" then return handler end end} end
local LocalPlayer13={Character=character()};local fall={Parent=remotes};local foreign={Parent={}}
'''+hook+r'''
assert(fn381(fall,{0.2,2},{})==nil and forwarded==0)
clock=600;a1544.State.noFallUntil=0
assert(fn381(fall,{0.2,2},{})==nil and forwarded==0,"travel protection must not expire during slow quests")
a1544.State.fallDamageBypassUntil=clock+10;a1544.State.scroomNoFallOverride=true
assert(fn381(fall,{0.2,2},{})==nil and forwarded==0,"old intentional-damage windows must not open a preparation gap")
remotes={};fall={Parent=remotes};LocalPlayer13.Character=character()
assert(fn381(fall,{0.2,2},{})==nil and forwarded==0,"the guard follows the current respawn's remotes")
assert(fn381(foreign,{0.2,2},{})=="sent" and forwarded==1)
assert(fn381(fall,{choice="Yes."})=="sent" and forwarded==2,"spawn/quest dialogue must remain available")
a1544.State.rotSupplierNoFall=false
assert(fn381(fall,{0.2,2},{})=="sent" and forwarded==3,"ROT damage works after the final spawn")
a1544.State.scroomNoFallOverride=false;a1544.State.fallDamageBypassUntil=0;Toggles6.NoFall.Value=true
assert(fn381(fall,{0.2,2},{})==nil and forwarded==3,"release preserves the user's separate NoFall setting")
a1544.State.fallDamageBypassUntil=clock+0.5
assert(fn381(fall,{0.2,2},{})=="sent" and forwarded==4,"the usual intentional damage bypass remains functional")
''')

    def test_rot_fall_guard_covers_quests_and_failed_final_spawn_then_rearms_for_next_cycle(self):
        route=self.part('        local fn695 = function()', '        local fn696 = function()')
        cleanup=self.part('        local fn696 = function()', '        a1849.Maid:Give(function()\n          tbl365[1] = false')
        self.run_luau(r'''
local a1849={State={}};local tbl365={true};local tbl366={false};local rotSupplier={};local calls={};local attempts=0;local cycles=0
local fn682=function(name)
 assert(a1849.State.rotSupplierNoFall,"both inn dialogues/resets need protection")
 calls[#calls+1]=name
 a1849.State.noFallUntil=0 -- The inn's old temporary lease may end here.
 if name=="Renova" then attempts+=1;return attempts>1 end
 return true
end
local fn679=function(_,name) assert(a1849.State.rotSupplierNoFall);calls[#calls+1]=name;return true end
local fn681=function() assert(a1849.State.rotSupplierNoFall);calls[#calls+1]="reset" end
local fn683=function() assert(a1849.State.rotSupplierNoFall);calls[#calls+1]="travel" end
local fn694=function()
 assert(not a1849.State.rotSupplierNoFall,"release only after the final inn succeeds")
 cycles+=1
 if cycles==1 then rotSupplier.routeStage="Santorini";return "restart" end
 return "teleporting"
end
local fn672=function() assert(a1849.State.rotSupplierNoFall) end
local tbl362={};local tbl363={};local vector326={}
local task={wait=function() assert(a1849.State.rotSupplierNoFall,"a failed inn must retain protection through its retry delay") end}
'''+route+cleanup+r'''
fn695()
assert(cycles==2 and attempts==3)
assert(table.concat(calls,",")=="Santorini,Brom,reset,travel,Fir,Renova,Renova,Santorini,Brom,reset,travel,Fir,Renova")
-- Cleanup must release the new guard even when no temporary flight is active.
a1849.State.rotSupplierNoFall=true;fn696();assert(a1849.State.rotSupplierNoFall==false)
-- A route error retains protection until its owner runs the same cleanup.
rotSupplier.routeStage="Fir";fn679=function() error("dialogue unavailable") end
assert(not pcall(fn695) and a1849.State.rotSupplierNoFall)
fn696();assert(a1849.State.rotSupplierNoFall==false)
''')

    def test_rot_fall_guard_is_ready_before_play_and_does_not_protect_receivers(self):
        toggle=self.part('        rotHidden:AddToggle("RotBotEnabled", {', '        a1849.State.rotWorkerRunning=')
        self.run_luau(r'''
local callback;local carrier=false;local jobs={};local tbl365={false};local Options9={}
local a1849={State={}};local rotSupplier={applyRendering=function() end,status={SetText=function() end}}
local qResult4={set=function() end,remove=function() end};local DResult3={};local fn670=function() return carrier end
local fn672=function() end;local iResult6={blatant=function() return "" end}
local channelResult={clearCommand=function() end}
local fn696=function() a1849.State.rotSupplierNoFall=false end
local Library9={Toggles={BlatantMode={Value=true},RotSupplierResume={Value=false}},Options={}}
local rotHidden={AddToggle=function(_,_,spec) callback=spec.Callback end}
local task={spawn=function(fn) jobs[#jobs+1]=fn end}
'''+toggle+r'''
callback(true)
assert(a1849.State.rotSupplierNoFall and #jobs==1,"guard must be set before the queued worker/Play starts")
callback(false);assert(not a1849.State.rotSupplierNoFall)
rotSupplier.routeStage="Fir";callback(true);assert(a1849.State.rotSupplierNoFall,"a safety resume before the final spawn is protected")
callback(false);rotSupplier.routeStage="collect";callback(true);assert(not a1849.State.rotSupplierNoFall)
callback(false);carrier=true;rotSupplier.routeStage=nil;callback(true)
assert(not a1849.State.rotSupplierNoFall,"receiver accounts must not acquire the supplier guard")
''')

    def test_rot_selector_refreshes_before_start_without_requiring_mode23(self):
        refresh=self.part('        local function rotRefreshPlayers()', '        local function rotCollectSelected()')
        worker=self.part('        local rotWalkElapsed = 0', '        rotSupplier.stop=function()')
        self.run_luau(r'''
local clock=0;local os={clock=function() return clock end};local tbl365={false};local tbl367={false};local rotWalkBusy=false
local LocalPlayer24={Name="Self"};local players={LocalPlayer24,{Name="Alt B"},{Name="Alt A"}}
local getResult26={GetPlayers=function() return players end};local tbl368={};local tbl369={};local set=0
local Options9={RotAlts={Value={Offline=true},SetValues=function(self,values) self.Values=values;set+=1 end}}
local fn697=function() return tbl365[1] end;local fn670=function() return true end
local batches=0;local rotCollectBatch=function() batches+=1 end
local a1849={Maid={Give=function() end}};local tick;local v1342={Heartbeat={Connect=function(_,fn) tick=fn end}}
local task={spawn=function(fn) fn() end};local rotWalkStatus={SetText=function() end};local fn672=function() end
'''+refresh+worker+r'''
tick(0.1);assert(set==1 and batches==0 and table.concat(Options9.RotAlts.Values,",")=="Alt A,Alt B,Offline")
Options9.RotAlts.Value["Alt A"]=true
clock=1.1;tick(0.1);assert(set==1 and Options9.RotAlts.Value["Alt A"],"unchanged refresh must preserve the chosen selection")
table.insert(players,{Name="New Alt"});clock=2.2;tick(0.1)
assert(set==2 and table.find(Options9.RotAlts.Values,"New Alt") and batches==0)
''')

    def test_rot_proximity_ignores_allies_local_clients_alts_and_uses_own_range(self):
        scan=self.part('        rotSupplier.proximityAlly=function(', '        rotSupplier.pauseForProximity=function(')
        self.run_luau(VEC+r'''
local own={UserId=1,Name="Self"};local friends={UserId=2,Name="Friend"};local localAlt={UserId=3,Name="PC Alt"}
local supplier={UserId=4,Name="Selected"};local enemy={UserId=5,Name="Enemy"}
for _,p in {own,friends,localAlt,supplier,enemy} do p.Character={FindFirstChild=function() return {Position=Vector3.new(p.UserId,0,0)} end} end
local LocalPlayer24=own;local Options9={RotProximity={Value=10},ProgProximity={Value=1000},RotAlts={Value={Selected=true}}}
local a1849={State={isFriend=function(p) return p==friends end,bladeLocalClients={isAlly=function(p) return p==localAlt end}}}
local rotSupplier={};local getResult26={GetPlayers=function() return {own,friends,localAlt,supplier,enemy} end}
local sResult10={root=function() return {Position=Vector3.new(0,0,0)} end}
'''+scan+r'''
assert(rotSupplier.proximityThreat()==enemy)
Options9.RotProximity.Value=4;assert(rotSupplier.proximityThreat()==nil,"Blade range must not control ROT")
Options9.RotProximity.Value=0;assert(rotSupplier.proximityThreat()==nil)
Options9.RotProximity.Value=10;a1849.State.isFriendly=function(p) return p==enemy end
assert(rotSupplier.proximityThreat()==nil,"explicitly selected allies are always excluded")
''')

    def test_rot_safety_menu_preserves_checkpoint_and_waits_for_manual_play_and_worker_exit(self):
        cancel=self.part('        rotSupplier.cancelSafety=function()', '        rotSupplier.proximityAlly=function(')
        pause=self.part('        rotSupplier.pauseForProximity=function(', '        local rotSafety=')
        self.run_luau(r'''
local rotSupplier={routeStage="Fir",workerRunning=true,status={SetText=function() end}}
local a1849={State={bladeStayHere=function() return true end}};local enabled=true;local starts=0;local forced=0
local Library9={Toggles={RotBotEnabled={SetValue=function(_,v) enabled=v;if v then starts+=1 end end}}}
local fn670=function() return false end;local rotWalkBusy=false;local jobs={};local clock=0;local os={clock=function() return clock end}
local task={spawn=function(fn) jobs[#jobs+1]=coroutine.create(fn) end,wait=function() coroutine.yield() end}
local menu=false;local root=false;local vResult6={forceMenu=function(active) assert(active() and not rotSupplier.workerRunning);forced+=1;menu=true;return true end,startMenu=function() return menu end}
local sResult10={root=function() return root end};local DResult3={hop=function() error("Stay cannot hop") end}
local function step() for _,co in jobs do if coroutine.status(co)~="dead" then local ok,err=coroutine.resume(co);assert(ok,err) end end end
'''+cancel+pause+r'''
rotSupplier.pauseForProximity("Enemy");assert(not enabled and a1849.State.bladeManualMenu)
step();assert(forced==0 and starts==0)
rotSupplier.workerRunning=false;step();assert(forced==1)
for i=1,10 do step() end;assert(starts==0,"no automatic Play")
menu=false;step();assert(starts==0,"wait for the character too")
root=true;step();assert(starts==1 and enabled and rotSupplier.routeStage=="Fir" and not a1849.State.rotManualMenu)
rotSupplier.pauseForProximity("Enemy");step();rotSupplier.cancelSafety();menu=false;root=true;step();assert(starts==1,"Stop cancels the delayed restart")
''')

    def test_rot_supplier_route_checkpoint_does_not_replay_finished_quests_after_menu(self):
        route=self.part('        local fn695 = function()', '        local fn696 = function()')
        self.run_luau(r'''
local tbl365={true};local rotSupplier={routeStage="Fir"};local calls={}
local a1849={State={}}
local fn679=function(_,name) calls[#calls+1]=name;return true end
local fn682=function(name) calls[#calls+1]=name;return true end
local fn681=function() error("already completed reset") end;local fn683=function() error("already completed travel") end
local fn694=function() calls[#calls+1]="ROT";return "teleporting" end
local fn672=function() end;local tbl362={};local tbl363={};local vector326={};local task={wait=function() end}
'''+route+r'''
fn695();assert(table.concat(calls,",")=="Fir,Renova,ROT")
''')

    def test_khei_disabled_blocks_saved_handoff_but_manual_button_toggles_start_stop(self):
        allowed=self.part('        __L3.kheiAllowed=function()', '        __L3.fn635 = function(')
        entry=self.part('        a1723.State.progKheiHandoff = function(', '        __L3.fn636 = function()')
        button=self.part('        progressionTab:AddButton({Text="Go To Khei / Parar tentativa"', '        __L3.Maid7 =')
        self.run_luau(r'''
local __L3={};local Toggles8={ProgGoToKhei={Value=false}};local a1723={State={}};local stored={khei_run="true"};local starts=0;local stops=0
local qResult3={get=function(k) return stored[k] end,set=function(k,v) stored[k]=v end,remove=function(k) stored[k]=nil end}
local tbl303={false};local tbl304={false};local num276=20;local fn534=function() end;local fn531=function() end;local fn532=function() end;local fn568=function() end
local task={spawn=function(fn) fn() end};local __L2={fn521=function() end}
local v1009=function() stops+=1;tbl303[1]=false;__L3.kheiHandoffActive=false;stored.khei_run=nil end
local button;local progressionTab={AddButton=function(_,opts) button=opts.Func end}
local game={PlaceId=5208655184};local num274=3541987450;local iResult5={allow=function() return true end}
local DResult2={setupResume=function() end};local fn535=function() end
'''+allowed+entry+r'''
a1723.State.progYaaldaHandoff=function() starts+=1 end
a1723.State.progKheiHandoff();assert(starts==0 and not tbl303[1] and stored.khei_run==nil,"saved intent must obey the current checkbox")
'''+button+r'''
button();assert(starts==1 and __L3.kheiManualRequested and not Toggles8.ProgGoToKhei.Value)
button();assert(stops==1 and not __L3.kheiManualRequested and not tbl303[1] and stored.khei_manual==nil)
''')

    def test_khei_delayed_dialogue_reply_is_cancelled_with_the_attempt(self):
        talk=self.part('        __L3.fn635 = function(', '        a1723.State.progYaaldaHandoff =')
        self.run_luau(r'''
local __L3={};local active=true;local sends=0;local clicks=0;local cb;local delayed={};local disconnected=0
local remote={IsA=function() return true end,OnClientEvent={Connect=function(_,fn) cb=fn;return {Disconnect=function() disconnected+=1 end} end},FireServer=function() sends+=1 end}
local npc={FindFirstChildWhichIsA=function() return {} end};local v970={FindFirstChild=function() return {GetChildren=function() return {remote} end} end}
local num291=0.1;local num292=0;local clock=0;local tick=function() return clock end
local tbl303={true};local fireclickdetector=function() clicks+=1;cb({speaker="Yaalda",choices={"Yes"}}) end;local fn534=function() end
local task={delay=function(_,fn) delayed[#delayed+1]=fn end,wait=function(dt) clock+=dt;active=false end}
'''+talk+r'''
__L3.fn635(npc,15,75,function() return active end)
assert(#delayed==1 and disconnected==1)
for _,fn in delayed do fn() end
assert(sends==0 and clicks==1,"Stop must suppress delayed Yes replies after a Khei attempt is cancelled")
''')

    def test_saved_khei_intent_cannot_bypass_auto_checkbox_without_authorized_manual_resume(self):
        branch=self.part('          elseif qResult3.get("khei_run") == "true" then', '        end)\n      end\n    end\n    tbl44.K')
        self.run_luau(r'''
local store={khei_run="true"};local starts=0;local authorized=false;local enabled=false
local qResult3={get=function(k) return store[k] end,remove=function(k) store[k]=nil end}
local __L3={kheiAllowed=function() return enabled or __L3Manual==true end,fn647=function() starts+=1 end}
-- Use the production helper's manual field in this fixture too.
__L3.kheiAllowed=function() return enabled or __L3.kheiManualRequested==true end
local DResult2={resumedFromHop=function() return authorized end}
local game={PlaceId=5208655184};local num274=3541987450
local a1723={State={progKheiHandoff=function() starts+=1 end}};local task={spawn=function(fn) fn() end}
local function resume()
 if false then
'''+branch+r'''
end
resume();assert(starts==0 and store.khei_run==nil)
store={khei_run="true",khei_manual="true"};resume();assert(starts==0 and store.khei_manual==nil)
store={khei_run="true",khei_manual="true"};authorized=true;resume();assert(starts==1)
store={khei_run="true"};authorized=false;enabled=true;resume();assert(starts==2)
''')

    def test_force_menu_fallback_yields_and_stop_cancels_instead_of_busy_spinning(self):
        force=self.part('      tbl151.forceMenu = function(', '      local fn307 = function()')
        self.run_luau(r'''
local active=true;local waits=0;local readiness=0
local fn305=function() return active end;local tResult={tagged=function() return false end}
local task={wait=function(dt) assert(dt>=0.1);waits+=1;if waits==2 then active=false end end}
local tbl151={startMenu=function() return nil end,waitMenuReady=function() readiness+=1 end,returnToMenu=function() return false end}
'''+force+r'''
assert(not tbl151.forceMenu(function() return active end) and waits==2 and readiness==1)
''')

if __name__ == '__main__':
    unittest.main()
