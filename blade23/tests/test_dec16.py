"""Behavior regressions for route resume, shared controls and terminal cleanup."""
import os
from pathlib import Path
import unittest
import test_route14 as baseline
VEC=baseline.VEC

ROOT=Path(__file__).resolve().parents[1]

class FullDecemberTests(unittest.TestCase):
    run_luau=baseline.RouteTests.run_luau
    part=baseline.RouteTests.part
    @classmethod
    def setUpClass(cls):
        cls.source=(ROOT/'sentinel.lua').read_text()
        cls.luau=os.environ.get('LUAU_BIN')

    def test_xp_wait_resume_accepts_new_character_only_at_same_server_wait_point(self):
        code=self.part('        __L3.bladeRestoreXPWait=function(', '        __L3.bladePauseForMenu=')
        self.run_luau(VEC+r'''
local point=Vector3.new(10,30,50);local root={Position=Vector3.new(10,12,50)}
local char={FindFirstChild=function() return root end};local LocalPlayer21={Character=char}
local __L3={bladeRoute={[8]=point}};local game={JobId="same"}
'''+code+r'''
assert(__L3.bladeRestoreXPWait({xpWaiting=true,jobId="same"}))
assert(__L3.bladeShrApproachCharacter==char and __L3.bladeLandedCharacter==char and __L3.bladeLandedPoint==8)
assert(not __L3.bladeRestoreXPWait({xpWaiting=true,jobId="different"}))
assert(not __L3.bladeRestoreXPWait({xpWaiting=false,jobId="same"}))
root.Position=Vector3.new(100,30,50)
assert(not __L3.bladeRestoreXPWait({xpWaiting=true,jobId="same"}),"a respawn elsewhere still needs the route")
''')

    def test_strict_route_ignores_stale_checkpoint_and_aborts_on_rollback(self):
        code=self.part('        local fn580 = function(', '        local near =')
        self.run_luau(VEC+r'''
local points={Vector3.new(0,0,0),Vector3.new(10,0,0),Vector3.new(10,10,0)}
local root={Position=points[1],Parent=true};local char={FindFirstChild=function() return root end}
local LocalPlayer21={Character=char};local tbl303={true};local tbl310
local sig=#points.."|"..tostring(points[1]).."|"..tostring(points[#points]);local v1010={sig=sig,idx=3}
local moves={};local writes={};local rollback=false
local fn539=function() end
local v1013=function(p) table.insert(moves,p);root.Position=p end
local qResult3={remove=function() end,setJSON=function(_,v) table.insert(writes,v.idx) end}
local task={wait=function(t) if rollback and t==0.15 then root.Position=Vector3.new(100,0,0) end end}
'''+code+r'''
assert(fn580(points,true) and #moves==3 and moves[1]==points[1] and writes[3]==3)
moves={};writes={};v1010={sig=sig,idx=3};rollback=true
assert(not fn580(points,true) and #moves==1 and #writes==0,"never advance beyond an unconfirmed tunnel waypoint")
rollback=false;moves={};v1010={sig=sig,idx=2}
assert(fn580(points,false) and #moves==2,"normal routes retain their resume checkpoints")
''')

    def test_teleport_lift_handles_external_fifteen_fps_and_overlapping_owners(self):
        code=self.part('    local fn59 = function()', '    local fn60 = function()')
        self.run_luau(r'''
local cap=15;local rendering=true
local setfpscap=function(v) cap=v end;local getfpscap=function() return cap end
local game={GetService=function() return {Set3dRenderingEnabled=function(_,v) rendering=v end} end}
local tbl44={cache={}}
'''+code+r'''
local u=tbl44.u();u.render("rot",false);assert(not rendering)
local release=u.lift();assert(cap==60 and rendering,"a cap set outside Sentinel must still be lifted")
local second=u.lift();u.set("lite",20);release();assert(cap==60 and rendering)
second();assert(cap==20 and not rendering)
second();assert(cap==20,"release is idempotent")
u.set("lite",nil);assert(cap==15,"restore the external 15 FPS limit exactly")
u.render("rot",true);assert(rendering)
u.render("lite",false);u.render("rot",false);u.render("rot",true);assert(not rendering)
u.render("lite",true);assert(rendering)
''')

    def test_ally_store_merges_concurrent_additions_and_removals_without_resurrection(self):
        code=self.part('      local function createAllyStore(', '        return store\n      end')+'        return store\n      end\n'
        self.run_luau(r'''
local function clone(v) if type(v)~="table" then return v end;local x={};for k,a in v do x[k]=clone(a) end;return x end
local disk,encoded={},{};local serial=0;local fail=false
local v2424={JSONEncode=function(_,v) serial+=1;local text=tostring(serial);encoded[text]=clone(v);return text end,
 JSONDecode=function(_,text) return clone(assert(encoded[text])) end}
local writefile=function(path,text) if fail then error("busy disk") end;disk[path]=text end
local readfile=function(path) return disk[path] end;local isfolder=function() return true end
local listfiles=function() local out={};for path in disk do table.insert(out,path) end;return out end
local cResult8={ensureFor=function() end};local LocalPlayer33={UserId=1};local os={time=function() return 10 end};local warn=function() end
'''+code+r'''
local av,bv={},{};local a=createAllyStore(av);LocalPlayer33.UserId=2;local b=createAllyStore(bv)
a.commit({[11]="Alice"});b.commit({[22]="Bob"});a.poll()
assert(av[11] and av[22] and bv[11] and bv[22],"independent writers cannot overwrite each other's additions")
a.commit({[22]="Bob"});b.commit({[11]="Alice",[22]="Bob",[33]="Cara"});a.poll()
assert(not av[11] and not bv[11] and av[33] and bv[33],"stale untouched entries cannot resurrect a removed ally")
LocalPlayer33.UserId=3;local cv={[11]="Stale"};local c=createAllyStore(cv)
assert(not cv[11] and cv[22] and cv[33],"shared tombstones take precedence over a stale legacy file")
fail=true;av[44]="Dan";assert(not a.commit(av));assert(a.dirty)
fail=false;a.commit(table.clone(av));c.poll();assert(cv[44] and not a.dirty,"retry a failed write without losing the edit")
b.commit({});a.poll();c.poll();assert(not av[22] and not cv[33])
''')

    def test_ally_pagination_uses_clickable_rows_and_keeps_offline_allies(self):
        code=self.part('        local allyBox=', '        a11260.Maid:Give(getResult42.PlayerAdded')
        self.run_luau(r'''
local rows,buttons,search,events={},{},nil,{}
local box={AddLabel=function() return {SetText=function(_,v) rows.label=v end} end,
 AddInput=function(_,_,spec) search=spec.Callback end,AddButton=function(_,spec)
 local btn={text=spec.Text,click=spec.Func,SetText=function(self,v) self.text=v end};table.insert(buttons,btn);return btn end}
local LocalPlayer33={UserId=1};local players={LocalPlayer33};for i=2,26 do table.insert(players,{UserId=i,Name=string.format("P%02d",i)}) end
local res464={[40]="Offline"};local getResult42={GetPlayers=function() return players end}
local allyPage={page=1,search="",rows={},buttons={}};local allyStore={elapsed=0,poll=function() return false end}
local Library17={};local toggled;local toggleFriend=function(p) toggled=p.UserId end
local fn1104=function() allyPage.refresh() end
local a11260={Tabs={Allies={AddLeftGroupbox=function() return box end}},Maid={Give=function() end}}
local v2420={Heartbeat={Connect=function(_,fn) events.tick=fn end}}
'''+code+r'''
allyPage.refresh();assert(#allyPage.buttons==8 and allyPage.rows[1].Name=="Offline")
buttons[10].click();assert(allyPage.page==2 and allyPage.rows[1].Name=="P09")
allyPage.buttons[1].click();assert(toggled==9)
search("p26");assert(allyPage.page==1 and allyPage.rows[1].UserId==26 and allyPage.buttons[2].text=="--")
search("40");assert(allyPage.rows[1].Name=="Offline")
''')

    def test_config_failed_setter_retries_and_does_not_mark_partial_restore_successful(self):
        code=self.part('        bladePrefs.restore=function()', '        local function allowBladeProfileSettings()')
        self.run_luau(r'''
local calls=0;local unreadable=false;local fail=true;local waits=0
local bladePrefs={file="test.json",controls=function() return {Speed={Type="Slider"}} end}
local a11542={State={}};local Library23={};local warn=function() end;local isfile=function() return true end
local task={wait=function() waits+=1 end}
local SaveManager={ReadConfig=function() if unreadable then return nil end;return {objects={{idx="Speed",type="Slider",value=100}}},"test.json" end,
 Parser={Slider={Load=function() calls+=1;if fail then error("setter not ready") end end}}}
'''+code+r'''
assert(not bladePrefs.restore() and calls==3 and a11542.State.bladeSettingsError and not a11542.State.bladeProfileLoaded)
assert(not a11542.State.loadingConfig)
fail=false;assert(bladePrefs.restore() and calls==4 and not a11542.State.bladeSettingsError and a11542.State.bladeProfileLoaded)
unreadable=true;assert(not bladePrefs.restore() and a11542.State.bladeSettingsError)
''')

    def test_ground_recovery_is_bounded_and_does_not_move_characters_above_mobs(self):
        code=self.part('        __L3.bladeRecoverGround=function(', '        __L3.bladeMovePoint=')
        self.run_luau(VEC+r'''
local clock=0;local os={clock=function() return clock end};local anchor=Vector3.new(0,10,0)
local root={Position=Vector3.new(0,-5,0)};local char={FindFirstChild=function() return root end};local LocalPlayer21={Character=char}
local __L3={bladeStatus=function() end,bladeLand=function() end};local tbl303={true};local moves=0;local probes=0
local HResult={safeInnPosition=function(_,point,drop) assert(point.Position==anchor and drop==24);probes+=1;return anchor end}
local fn580=function(points,strict) assert(strict);moves+=1;root.Position=points[1];return true end
local near=function(p,n) return (root.Position-p).Magnitude<=n end
'''+code+r'''
assert(__L3.bladeRecoverGround(anchor) and moves==1 and probes==1)
for i=1,100 do __L3.bladeRecoverGround(anchor) end;assert(probes==1,"recovery cannot raycast on every hot-loop call")
clock=2;root.Position=Vector3.new(0,25,0);assert(__L3.bladeRecoverGround(anchor) and moves==1,"above a mob pile is not below the floor")
clock=4;root.Position=Vector3.new(100,-5,0);assert(__L3.bladeRecoverGround(anchor) and moves==1,"do not snap distant accounts to a trainer")
''')

    def test_emergency_reset_does_not_kill_the_new_avatar_or_wait_for_worker(self):
        code=self.part('        rotSupplier.emergencyReset=function()', '        rotBotTab:AddButton({Text="Force reset"')
        self.run_luau(r'''
local clock=0;local os={clock=function() return clock end};local kills=0;local stopped=0
local hum={Health=100};local old={FindFirstChildOfClass=function() return hum end};local new={}
local LocalPlayer24={Character=old};local Library9={}
local rotSupplier={status={SetText=function() end},stop=function() stopped+=1 end}
local sResult10={clearVeil=function() end,kill=function() kills+=1 end}
local job;local task={spawn=function(fn) job=fn end,wait=function(t) clock+=t;if clock>=0.2 then LocalPlayer24.Character=new end end}
'''+code+r'''
rotSupplier.emergencyReset();assert(stopped==1 and kills==0);job();assert(kills==1 and not rotSupplier.emergencyToken)
LocalPlayer24.Character=old;rotSupplier.emergencyReset();rotSupplier.emergencyToken=nil;job();assert(kills==1,"Stop cancels the emergency worker too")
''')

    def test_uber_finish_waits_for_corner_and_keeps_finish_stage_after_rollback(self):
        code=self.part('        __L3.kheiFinishStep=function(', '        __L3.kheiFinish=function(')
        self.run_luau(VEC+r'''
local vector36=Vector3.new(0,0,0);local vector37=Vector3.new(10,0,0);local root={Position=vector36}
local hum={Health=100,Sit=true,PlatformStand=true,ChangeState=function() end}
local char={FindFirstChildOfClass=function() return hum end};local LocalPlayer21={Character=char}
local tbl303={true};local tbl308={{}};local stop=0;local exit=0;local notified=0;local landed=0;local moved=false
local __L3={fn646=function(step) tbl308[1].phase="KHEI";tbl308[1].kheiStep=step end,bladeLand=function() landed+=1 end}
local __L2={scopedResult={embedWith=function() error("webhook not delivered in this test") end},fn510=function() return "" end,fn511=function() return "" end}
local fn555=function() return {} end;local fn535=function() notified+=1 end;local fn542=function() end;local getServerValue=function() return 0 end
local task={spawn=function() end,wait=function() end};local fn497=function() return char end
local v969={HasTag=function() return false end};local near=function(v,n) return (root.Position-v).Magnitude<=n end
local fn580=function(points,strict) assert(strict and points[1]==vector37);if moved then root.Position=vector37 end;return moved end
local v1009=function(explicit) assert(explicit);stop+=1;tbl303[1]=false end
local a1723={State={safeTerminate=function() exit+=1 end}};local Enum={HumanoidStateType={GettingUp=1}}
'''+code+r'''
assert(not __L3.kheiFinishStep("Uber") and tbl308[1].phase=="KHEI" and tbl308[1].kheiStep=="finish" and stop==0)
assert(not hum.Sit and not hum.PlatformStand and notified==1,"get off the bed even when already titled")
moved=true;assert(__L3.kheiFinishStep("Uber") and tbl308[1].phase=="DONE" and stop==1 and exit==1 and landed==1 and notified==1)
''')

    def test_sigil_key_broadcast_is_idempotent_skips_suppliers_and_stops_receivers(self):
        code=self.part('        __L3.sigilKey={', '        fn531(false)\n        __L3.hiddenSetup:AddButton')
        self.run_luau(r'''
local clock=100;local disk={};local serial=0;local os={clock=function() return clock end,time=function() return math.floor(clock) end}
local writefile=function(path,value) disk[path]=value end;local readfile=function(path) return disk[path] end;local isfile=function(path) return disk[path]~=nil end
local http={GenerateGUID=function() serial+=1;return tostring(serial) end,JSONEncode=function(_,v) return v end,JSONDecode=function(_,v) return v end}
local task={spawn=function(fn,arg) fn(arg) end}
local tbl44={c=function() return {ensureFor=function() end} end}
local function client(id,supplier)
 local Options8={};local Toggles8={RotBotEnabled={Value=supplier}};local tbl303={false};local started,stopped=0,0;local poll
 local __L3={};__L3.progStartClick=function() started+=1;tbl303[1]=true end
 local v1009=function(explicit) assert(explicit);stopped+=1;tbl303[1]=false end
 local a1723={State={},Library={},Maid={Give=function() end}};local LocalPlayer21={UserId=id};local aResult22={HttpService=http}
 local v967={Heartbeat={Connect=function(_,fn) poll=fn end}}
 local progressionTab={AddLabel=function() return {AddKeyPicker=function(_,key,spec) Options8[key]={Value=spec.Default} end} end,
 AddToggle=function(_,key,spec) Toggles8[key]={Value=spec.Default} end}
'''+code+r'''
 Options8.ProgToggleKey.Value="F7";Toggles8.ProgKeyAllClients.Value=true
 return {press=__L3.sigilKeyPress,poll=function() poll(0.5) end,counts=function() return started,stopped end,
 state=a1723.State,options=Options8,toggles=Toggles8,active=tbl303}
end
local a=client(1,false);local b=client(2,false);local supplier=client(3,true)
a.press();b.poll();supplier.poll();assert(a.counts()==1 and b.counts()==1 and supplier.counts()==0)
b.poll();assert(b.counts()==1,"a command is consumed only once")
clock+=1;a.press();b.poll();local _,as=a.counts();local _,bs=b.counts();assert(as==1 and bs==1 and not a.active[1] and not b.active[1])
clock+=1;b.options.ProgToggleKey.Value="F6";a.press();b.poll();assert(b.counts()==1,"different configured keys must not receive this command")
clock+=1;a.press();b.options.ProgToggleKey.Value="F7";b.poll()
clock+=1;a.press();clock+=6;b.poll();assert(b.counts()==1,"expired commands cannot unexpectedly start an account")
''')

    def test_rot_walk_retargets_when_a_closer_ready_alt_appears(self):
        code=self.part('        local function rotCollectSelected()', '        -- Continue directly to the next ready victim;')
        self.run_luau(VEC+r'''
local clock=0;local os={clock=function() return clock end};local down=false;local sent={}
local old={Name="Far",UserId=2,Parent=true,distance=25,Character={FindFirstChild=function() end}}
local new={Name="Near",UserId=3,Parent=true,distance=2,Character={FindFirstChild=function() end}}
local LocalPlayer24={};local names={"Far","Near"};local players={Far=old,Near=new}
local fn697=function() return true end;local fn699=function() return false end;local fn698=function() return names end
local rotDelivery={closeDialogue=function() return true end};local rotPickupRetry={};local queueRoster=function() return {} end
local rotTargetDown=function(c) return c==old.Character or c==new.Character and down end
local v1345={HasTag=function() return false end};local a1849={State={}};local rotWalkStatus={SetText=function() end}
local MResult={playerByName=function(n) return players[n] end,distanceTo=function(p) return p.distance end,rootOf=function(p) return {Position=Vector3.new(p.distance,0,0)} end}
local fn702=function(p) table.insert(sent,p.Name);return true end;local fn703=function() return true end
local rotWalkTo=function(_,allowed) assert(allowed());down=true;clock=0.21;assert(not allowed(),"closer ready alt cancels the old walk") end
'''+code+r'''
rotCollectSelected();assert(#sent==0)
rotCollectSelected();assert(#sent==1 and sent[1]=="Near")
''')

class LiteDecemberTests(FullDecemberTests):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.source=(ROOT/'lite/sentinel.lua').read_text()
