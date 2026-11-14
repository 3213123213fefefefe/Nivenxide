-- Ashen Canyon | Execute no cliente de Gaia. Use Fechar para remover.
-- Só cria marcações locais. Os objetos do mapa mantêm suas propriedades.
local Workspace = game:GetService("Workspace")
local Players = game:GetService("Players")
local CollectionService = game:GetService("CollectionService")

local FOLDER_NAME = "AshenCanyon_Interagiveis"
local INTERVAL = 2
local MAX_HIGHLIGHTS = 24
local LABEL_DISTANCE = 1250
local GREEN = Color3.fromRGB(65, 255, 100)
local THROUGH_WALLS = true

local previous = Workspace:FindFirstChild(FOLDER_NAME)
if previous then
    if previous:IsA("Folder") and previous:GetAttribute("AshenCanyonOverlay") == true then
        previous:Destroy()
    else
        warn("[Ashen Canyon] Já existe um objeto com o nome " .. FOLDER_NAME)
        return
    end
end

local player = Players.LocalPlayer
local playerGui = player and player:WaitForChild("PlayerGui", 8)
if not playerGui then
    warn("[Ashen Canyon] Entre em Gaia antes de executar o script.")
    return
end

-- Volumes relacionados à região, conforme os marcadores usados no chat anterior.
local areaNames = {
    ["Ashen Canyon"] = true, ["Ashen Heights"] = true, ["Ashleaf"] = true,
    ["Painted Path"] = true, ["Origin Temple"] = true, ["Temple Grounds"] = true,
    ["Forbidden Interior"] = true, ["The Fading Cells"] = true, ["Witchwood"] = true,
    ["Ischemia"] = true, ["Sanguine Respite"] = true, ["Light's Bastion"] = true,
    ["Sieg's Pass"] = true, ["Dragon's Chimney"] = true, ["Dragon Roost"] = true,
    ["Sealed Forest"] = true, ["Crumbling Pass"] = true, ["Ageless Gulch"] = true,
    ["Vessel's Mausoleum"] = true, ["The Winding Cavern"] = true,
    ["Ashen Ascent"] = true, ["Sullen Field"] = true, ["Sundered Thicket"] = true,
    ["Sages' Canopy"] = true, ["Manor Grounds"] = true, ["Cenna's View"] = true,
    ["Opulent Ruins"] = true,
}

-- Referências anteriores para quando o volume não cobrir a entrada ou o subsolo.
local landmarks = {
    {position = Vector3.new(-2538, 967, -5446), radius = 250},
    {position = Vector3.new(-435, 985, -5220), radius = 280},
    {position = Vector3.new(-2971, 701, -2557), radius = 250},
}
local interactionFlags = {
    "Interactable", "Interagivel", "Clickable", "Pickup", "Collectible",
    "Collectable", "QuestInteractable",
}
local signalTypes = {
    ClickDetector = true, DragDetector = true, ProximityPrompt = true, Dialog = true,
    Tool = true,
}

local folder = Instance.new("Folder")
folder.Name = FOLDER_NAME
folder:SetAttribute("AshenCanyonOverlay", true)
folder.Parent = Workspace

local hud = Instance.new("ScreenGui")
hud.Name = "AshenCanyonStatus"
hud.ResetOnSpawn = false
hud.DisplayOrder = 40

local status = Instance.new("TextLabel")
status.AnchorPoint = Vector2.new(0.5, 0)
status.Position = UDim2.fromScale(0.5, 0)
status.Size = UDim2.fromOffset(345, 48)
status.BackgroundColor3 = Color3.fromRGB(12, 22, 16)
status.BackgroundTransparency = 0.2
status.TextColor3 = GREEN
status.TextSize = 14
status.Font = Enum.Font.GothamBold
status.TextWrapped = true
status.Text = "Ashen Canyon · procurando interações…"
status.Parent = hud

local close = Instance.new("TextButton")
close.Position = UDim2.new(1, 4, 0, 0)
close.Size = UDim2.fromOffset(58, 48)
close.BackgroundColor3 = status.BackgroundColor3
close.TextColor3 = GREEN
close.TextSize = 14
close.Font = Enum.Font.GothamBold
close.Text = "Fechar"
close.Parent = status
close.Activated:Connect(function()
    folder:Destroy()
end)
hud.Parent = playerGui

local signals = {}
local trinkets = {}
local overlays = {}
local lastCount

local function track(instance)
    if signalTypes[instance.ClassName] then
        signals[instance] = true
    elseif instance.Name == "ID" then
        local part = instance.Parent
        if part and part.Parent == Workspace and part:IsA("BasePart") and part.Name == "Part" then
            -- Gaia replica trinkets como Workspace.Part com um filho ID.
            trinkets[part] = true
        end
    end
end

local function collectArea()
    local markers = {}
    local hasCanyon = false
    local root = Workspace:FindFirstChild("AreaMarkers")
    if root then
        for _, marker in ipairs(root:GetDescendants()) do
            if marker:IsA("BasePart") and areaNames[marker.Name] then
                table.insert(markers, {
                    frame = marker.CFrame,
                    extent = marker.Size * 0.5 + Vector3.new(70, 165, 70),
                })
                if marker.Name == "Ashen Canyon" then
                    hasCanyon = true
                end
            end
        end
    end
    return root, markers, hasCanyon
end

local function inArea(position, markers, hasCanyon)
    for _, landmark in ipairs(landmarks) do
        if (position - landmark.position).Magnitude <= landmark.radius then
            return true
        end
    end
    for _, marker in ipairs(markers) do
        local relative = marker.frame:PointToObjectSpace(position)
        local extent = marker.extent
        if math.abs(relative.X) <= extent.X and math.abs(relative.Y) <= extent.Y
            and math.abs(relative.Z) <= extent.Z then
            return true
        end
    end
    -- Caixa aproximada com base na varredura de Gaia quando o marcador principal não carregou.
    return not hasCanyon and position.X >= -3300 and position.X <= 400
        and position.Y >= 350 and position.Y <= 1850
        and position.Z >= -5750 and position.Z <= -1950
end

local function canInteract(signal)
    if signal:IsA("ProximityPrompt") or signal:IsA("DragDetector") then
        return signal.Enabled and signal.MaxActivationDistance > 0
    end
    if signal:IsA("ClickDetector") then
        return signal.MaxActivationDistance > 0
    end
    return true
end

local function resolveTarget(source, isDetector, npcFolder)
    local current = isDetector and source.Parent or source
    if not current then
        return nil
    end
    local position, visual, anchor
    if current:IsA("Attachment") then
        position = current.WorldPosition
    end
    while current and current ~= Workspace do
        if current:IsA("Model") and Players:GetPlayerFromCharacter(current) then
            return nil
        end
        if current:IsA("BasePart") then
            visual = visual or current
            anchor = anchor or current
            position = position or current.Position
        elseif current:IsA("Model") then
            if not visual or current.Parent == npcFolder then
                visual = current
                position = position or current:GetPivot().Position
            end
        elseif current:IsA("Tool") and not visual then
            local handle = current:FindFirstChild("Handle")
            if handle and handle:IsA("BasePart") then
                visual, anchor = handle, handle
                position = position or handle.Position
            end
        end
        current = current.Parent
    end
    return visual, anchor, position
end

local function getLabel(target, source)
    local name = target.Name
    if source:IsA("ProximityPrompt") and source.ObjectText ~= "" then
        return source.ObjectText
    end
    if name == "Part" or name == "Union" or name == "UnionOperation" or name == "MeshPart" then
        return "Interação · " .. source.ClassName
    end
    if name == "Handle" and target.Parent:IsA("Tool") then
        return target.Parent.Name
    end
    return name
end

local function clearOverlay(overlay)
    if overlay.highlight then
        overlay.highlight:Destroy()
    end
    if overlay.label then
        overlay.label:Destroy()
    end
end

local function updateOverlay(row, rank)
    local target = row.target
    local overlay = overlays[target]
    if not overlay then
        overlay = {}
        overlays[target] = overlay
    end

    local name = getLabel(target, row.source)
    local near = row.distance <= LABEL_DISTANCE
    local visibleGeometry = not target:IsA("BasePart") or target.Transparency < 0.99
    local needsHighlight = rank <= MAX_HIGHLIGHTS and near and visibleGeometry
    if needsHighlight and not overlay.highlight then
        local effect = Instance.new("Highlight")
        effect.Name = name
        effect.Adornee = target
        effect.FillColor = GREEN
        effect.OutlineColor = GREEN
        effect.FillTransparency = 0.4
        effect.OutlineTransparency = 0
        effect.DepthMode = THROUGH_WALLS and Enum.HighlightDepthMode.AlwaysOnTop
            or Enum.HighlightDepthMode.Occluded
        effect.Parent = folder
        overlay.highlight = effect
    elseif not needsHighlight and overlay.highlight then
        overlay.highlight:Destroy()
        overlay.highlight = nil
    end

    local anchor = row.anchor
    if not anchor and target:IsA("Model") then
        anchor = target.PrimaryPart or target:FindFirstChildWhichIsA("BasePart", true)
    end
    if near and anchor and not overlay.label then
        local effect = Instance.new("BillboardGui")
        effect.Name = name
        effect.Adornee = anchor
        effect.AlwaysOnTop = THROUGH_WALLS
        effect.LightInfluence = 0
        effect.Size = UDim2.fromOffset(166, 24)
        effect.StudsOffsetWorldSpace = Vector3.new(0, 2, 0)
        effect.MaxDistance = LABEL_DISTANCE

        local label = Instance.new("TextLabel")
        label.BackgroundColor3 = status.BackgroundColor3
        label.BackgroundTransparency = 0.25
        label.Size = UDim2.fromScale(1, 1)
        label.Text = "●  " .. name
        label.TextColor3 = GREEN
        label.TextSize = 13
        label.Font = Enum.Font.GothamBold
        label.TextTruncate = Enum.TextTruncate.AtEnd
        label.Parent = effect
        effect.Parent = playerGui
        overlay.label = effect
    elseif near and anchor then
        overlay.label.Adornee = anchor
    elseif overlay.label then
        overlay.label:Destroy()
        overlay.label = nil
    end
end

local function refresh()
    local markerFolder, markers, hasCanyon = collectArea()
    local npcFolder = Workspace:FindFirstChild("NPCs")
    local seen, rows = {}, {}
    local camera = Workspace.CurrentCamera
    local observer = camera and camera.CFrame.Position or landmarks[1].position

    local function consider(source, isDetector)
        if not source:IsDescendantOf(Workspace) or source:IsDescendantOf(folder) then
            return
        end
        if markerFolder and source:IsDescendantOf(markerFolder) then
            return
        end
        local target, anchor, position = resolveTarget(source, isDetector, npcFolder)
        if not target or seen[target] or not position or not inArea(position, markers, hasCanyon) then
            return
        end
        seen[target] = true
        table.insert(rows, {target = target, anchor = anchor, source = source,
            distance = (position - observer).Magnitude})
    end

    for signal in pairs(signals) do
        if canInteract(signal) then
            consider(signal, not signal:IsA("Tool"))
        end
    end
    for part in pairs(trinkets) do
        if part.Parent == Workspace and part:FindFirstChild("ID") then
            consider(part, false)
        else
            trinkets[part] = nil
        end
    end
    local ores = Workspace:FindFirstChild("Ores")
    if ores then
        for _, ore in ipairs(ores:GetChildren()) do
            if ore:IsA("BasePart") and ore.Transparency < 0.99 then
                consider(ore, false)
            end
        end
    end
    for _, flag in ipairs(interactionFlags) do
        for _, instance in ipairs(CollectionService:GetTagged(flag)) do
            consider(instance, false)
        end
    end

    for target, overlay in pairs(overlays) do
        if not seen[target] then
            clearOverlay(overlay)
            overlays[target] = nil
        end
    end
    table.sort(rows, function(a, b)
        return a.distance < b.distance
    end)
    local nearby = 0
    for rank, row in ipairs(rows) do
        updateOverlay(row, rank)
        if row.distance <= LABEL_DISTANCE then
            nearby = nearby + 1
        end
    end

    local nearest = rows[1]
    if nearest then
        status.Text = ("Ashen Canyon · %d/%d alvos próximos\nMais perto: %s (%d studs)")
            :format(nearby, #rows, getLabel(nearest.target, nearest.source), math.floor(nearest.distance))
    else
        status.Text = "Ashen Canyon · 0 alvos carregados\nEntre na região e aguarde a próxima busca."
    end

    if #rows ~= lastCount then
        lastCount = #rows
        folder:SetAttribute("AlvosDetectados", lastCount)
        print(("[Ashen Canyon] %d alvo(s) detectado(s) no Workspace."):format(lastCount))
    end
end

local added = Workspace.DescendantAdded:Connect(track)
local removing = Workspace.DescendantRemoving:Connect(function(instance)
    signals[instance] = nil
    trinkets[instance] = nil
end)
folder.Destroying:Connect(function()
    added:Disconnect()
    removing:Disconnect()
    for _, overlay in pairs(overlays) do
        clearOverlay(overlay)
    end
    hud:Destroy()
end)

for _, instance in ipairs(Workspace:GetDescendants()) do
    track(instance)
end

task.spawn(function()
    while folder.Parent == Workspace do
        local ok, err = pcall(refresh)
        if not ok then
            warn("[Ashen Canyon] " .. tostring(err))
            folder:Destroy()
            break
        end
        task.wait(INTERVAL)
    end
end)
print("[Ashen Canyon] Painel ligado. Veja a contagem no topo do jogo.")
