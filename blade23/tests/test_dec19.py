"""Khei travel keeps support across waypoint validation and replication delays."""
import os
from pathlib import Path
import unittest
import test_route14 as baseline

ROOT=Path(__file__).resolve().parents[1]
VEC=baseline.VEC+'\nVector3.zero=Vector3.new(0,0,0)\n'

class KheiTravelTests(unittest.TestCase):
    run_luau=baseline.RouteTests.run_luau
    part=baseline.RouteTests.part
    @classmethod
    def setUpClass(cls):
        cls.source=(ROOT/'sentinel.lua').read_text()
        cls.luau=os.environ.get('LUAU_BIN')

    def test_support_survives_delayed_frames_and_restores_owned_state_on_cleanup(self):
        code=self.part('        __L3.kheiTravelBegin=function()', '        __L3.kheiWalkTrainer=function()')
        self.run_luau(VEC+r'''
local tbl303={true};local tbl307={};local newResult61={};local __L3={}
local root={Parent=true,CanCollide=false,AssemblyLinearVelocity=Vector3.new(0,-100,0)}
local body={Parent=true,CanCollide=true};local part={Parent=true,CanCollide=true}
for _,p in {root,body,part} do p.IsA=function(_,kind) return kind=="BasePart" end end
local freefall=true;local hum={Parent=true,Health=100,GetStateEnabled=function() return freefall end,
 SetStateEnabled=function(_,_,value) freefall=value end,ChangeState=function() end}
local heartbeat,added;local connections=0;local disconnected=0
local function event(slot) return {Connect=function(_,fn)
 connections+=1;if slot=="tick" then heartbeat=fn else added=fn end
 local off=false;return {Disconnect=function() if not off then off=true;disconnected+=1 end end}
end} end
local character={FindFirstChild=function() return root end,FindFirstChildOfClass=function() return hum end,
 GetDescendants=function() return {root,body} end,DescendantAdded=event("add")}
local LocalPlayer21={Character=character};local v967={Heartbeat=event("tick")}
local force;local destroyed=0;local Instance={new=function(kind)
 assert(kind=="BodyVelocity");force={Destroy=function(self) destroyed+=1;self.Parent=nil end};return force
end}
local Enum={HumanoidStateType={Freefall=5,Physics=16}}
'''+code+r'''
local guard=assert(__L3.kheiTravelBegin())
assert(force.Parent==root and force.MaxForce.Y==math.huge and force.Velocity==Vector3.zero and not freefall)
assert(root.AssemblyLinearVelocity==Vector3.zero and not body.CanCollide)
added(part);assert(not part.CanCollide)
for i=1,100 do root.AssemblyLinearVelocity=Vector3.new(0,-40,0);heartbeat() end
assert(root.AssemblyLinearVelocity==Vector3.zero and force.Parent==root and not freefall,"gaps between tweens keep physical support")
assert(__L3.kheiTravelBegin()==guard and connections==2,"retries must reuse one guard, not leak per-frame callbacks")
newResult61.kheiTravel();assert(freefall and body.CanCollide and part.CanCollide and not root.CanCollide)
assert(destroyed==1 and disconnected==2 and __L3.kheiTravel==nil)
guard.close();assert(destroyed==1,"cleanup must be idempotent")
guard=__L3.kheiTravelBegin();LocalPlayer21.Character={};heartbeat()
assert(guard.closed and __L3.kheiTravel==nil and destroyed==2,"never keep an old-character guard alive after respawn")
''')

    def test_rollback_retries_pending_waypoint_without_skipping_or_losing_support(self):
        code=self.part('        __L3.kheiWalkTrainer=function()', '        __L3.fn643 = function(')
        self.run_luau(VEC+r'''
local root={Position=Vector3.new(0,0,0)};local alive=true;local rollback=true;local tbl303={true};local v1010={idx=5}
local route={Vector3.new(10,1,0),Vector3.new(10,2,10),Vector3.new(10,30,10)}
local travel={root=root,index=1,retries=0,alive=function() return alive end}
local __L3={tbl332=route,kheiTravelBegin=function() return travel end,progStatusLabel={SetText=function() end}}
local qResult3={remove=function() end};local fn539=function() assert(alive) end;local fn534=function() end
local moves={};local v1013=function(point) table.insert(moves,point);root.Position=point end
local task={wait=function(seconds)
 assert(alive,"support must be held during every validation/backoff wait")
 if rollback and seconds==0.15 and #moves==2 then root.Position=Vector3.new(100,2,10) end
end}
'''+code+r'''
assert(not __L3.kheiWalkTrainer() and travel.index==2 and travel.retries==1 and #moves==2 and v1010==nil)
rollback=false;assert(__L3.kheiWalkTrainer() and travel.index==4 and #moves==4)
assert(moves[3]==route[2] and moves[4]==route[3],"retry the unconfirmed waypoint, then finish the complete underground path")
assert(__L3.kheiWalkTrainer() and #moves==4,"a live finished cursor does not replay the tunnel")
alive=false;assert(not __L3.kheiWalkTrainer(),"Stop/respawn cancels movement")
''')

    def test_tween_cleanup_does_not_enable_freefall_during_owned_khei_travel(self):
        code=self.part('        v1013 = function(', '        a1723.State.progWaitDanger =')
        self.run_luau(VEC+r'''
local freefall=true;local states={};local render=0;local heartbeat=0;local disconnected=0
local root={Parent=true,Position=Vector3.new(500,600,700)}
local hum={SetStateEnabled=function(_,_,value) freefall=value end,ChangeState=function(_,value) table.insert(states,value) end}
local character={FindFirstChild=function() return root end,FindFirstChildOfClass=function() return hum end}
local LocalPlayer21={Character=character};local tbl303={true};local tbl307={}
local __L3={bladeEnabled=function() return false end,kheiTravel={character=character,alive=function() return true end}}
local Options8={TrinketBotSpeed={Value=100}};local sResult7={clearVeil=function() end};local fn499=function() end
local function signal(kind) return {Connect=function() if kind=="heartbeat" then heartbeat+=1 else render+=1 end
 return {Disconnect=function() disconnected+=1 end} end} end
local v967={Heartbeat=signal("heartbeat"),RenderStepped=signal("render")}
local v968={Create=function(_,part,info,goal)
 local complete;return {Completed={Connect=function(_,fn) complete=fn;return {Disconnect=function() end} end},
 Play=function() part.Position=goal.CFrame.Position;complete() end,Cancel=function() end,Destroy=function() end}
end}
local __NATIVE={[106]=function() return function() end end,[107]=function(done) return function() assert(done[1]) end end}
local TweenInfo={new=function() return {} end};local Enum={EasingStyle={Linear=1}}
local CFrame={new=function(p) return {Position=p} end};local typeof=function() return "Vector3" end
local task={wait=function() end};local v1013
'''+code+r'''
v1013(Vector3.new(600,600,700));assert(not freefall and heartbeat==1 and render==0 and disconnected==1)
assert(root.AssemblyLinearVelocity==Vector3.zero and states[#states]~=5 and not tbl307.tween)
__L3.kheiTravel=nil;v1013(Vector3.new(700,600,700))
assert(freefall and render==1 and states[#states]==5,"other movement retains its existing cleanup")
''')

class LiteKheiTravelTests(KheiTravelTests):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.source=(ROOT/'lite/sentinel.lua').read_text()
