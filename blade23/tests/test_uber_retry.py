import unittest
import test_route14 as base

class UberRetryTests(unittest.TestCase):
    run_luau=base.RouteTests.run_luau
    part=base.RouteTests.part
    setUpClass=classmethod(base.RouteTests.setUpClass.__func__)

    def test_retries_mirror_until_title_and_releases_pin_on_success_or_stop(self):
        code=self.part('        __L3.kheiTrainerRetry=function(', '        __L3.fn643 = function(')
        self.run_luau(r'''
local clock=0;local os={clock=function() return clock end};local active=true;local title=""
local root={Parent=true,Anchored=false,CFrame={}};local calls=0;local mirrors=0;local cancel=false
local travel={root=root,wasAnchored=false,alive=function() return active end}
local __L3={kheiTravel=travel,tbl331={},fn644=function()
 mirrors+=1;if mirrors==3 then title="Uber" end;return mirrors~=1
end}
local fn496=function() return title end;local fn534=function() end
local fn588=function() assert(root.Anchored and travel.pin==root.CFrame);calls+=1 end
local task={wait=function(dt) clock+=dt;assert(root.Anchored and travel.pin);if cancel then active=false end end}
'''+code+r'''
assert(__L3.kheiTrainerRetry({})=="Uber" and mirrors==3 and calls==3 and clock>=8)
assert(not root.Anchored and travel.pin==nil)
title="";cancel=true;assert(__L3.kheiTrainerRetry({})==nil)
assert(not root.Anchored and travel.pin==nil)
''')
