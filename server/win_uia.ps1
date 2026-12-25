param(
  [switch]$Server,
  [ValidateSet('tree','invoke','set_text')][string]$Action = 'tree',
  [long]$Hwnd = 0,
  [string]$Name = '',
  [string]$AutomationId = '',
  [string]$ControlType = '',
  [string]$Text = '',
  [int]$Index = 0,
  [int]$MaxDepth = 4,
  [int]$MaxItems = 120,
  [string]$NameFilter = '',
  [bool]$IncludePatterns = $false
)

$ErrorActionPreference = 'Stop'
[Console]::InputEncoding = [System.Text.Encoding]::UTF8
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8

Add-Type -AssemblyName UIAutomationClient, UIAutomationTypes

$AE = [System.Windows.Automation.AutomationElement]
$TS = [System.Windows.Automation.TreeScope]
$IP = [System.Windows.Automation.InvokePattern]::Pattern
$TP = [System.Windows.Automation.TogglePattern]::Pattern
$SIP = [System.Windows.Automation.SelectionItemPattern]::Pattern
$ECP = [System.Windows.Automation.ExpandCollapsePattern]::Pattern
$VP = [System.Windows.Automation.ValuePattern]::Pattern
$Walker = [System.Windows.Automation.TreeWalker]::ControlViewWalker

$TreeCache = [System.Windows.Automation.CacheRequest]::new()
$TreeCache.Add($AE::NameProperty)
$TreeCache.Add($AE::AutomationIdProperty)
$TreeCache.Add($AE::ClassNameProperty)
$TreeCache.Add($AE::ControlTypeProperty)
$TreeCache.Add($AE::IsEnabledProperty)
$TreeCache.Add($AE::BoundingRectangleProperty)
$TreeCache.TreeScope = $TS::Element

function Get-ShortType($ct) {
  try { return ($ct.ProgrammaticName -replace '^ControlType\.', '') } catch { return '' }
}

function Get-PatternNames($el) {
  $names = @()
  try {
    foreach ($p in $el.GetSupportedPatterns()) {
      $names += ($p.ProgrammaticName -replace 'PatternIdentifiers\.Pattern$', '')
    }
  } catch {}
  return ,@($names)
}

function Get-RectObj($r) {
  try {
    if ($null -eq $r -or [double]::IsInfinity($r.Left) -or [double]::IsNaN($r.Left)) { return $null }
    return @{
      left = [int][math]::Round($r.Left)
      top = [int][math]::Round($r.Top)
      width = [int][math]::Round($r.Width)
      height = [int][math]::Round($r.Height)
    }
  } catch { return $null }
}

function Find-Matches($root, [string]$name, [string]$automationId, [string]$controlType) {
  $conds = New-Object System.Collections.Generic.List[System.Windows.Automation.Condition]
  if ($name) { $conds.Add([System.Windows.Automation.PropertyCondition]::new($AE::NameProperty, $name)) }
  if ($automationId) { $conds.Add([System.Windows.Automation.PropertyCondition]::new($AE::AutomationIdProperty, $automationId)) }
  if ($controlType) {
    $ctProp = [System.Windows.Automation.ControlType].GetField($controlType)
    if ($ctProp) {
      $conds.Add([System.Windows.Automation.PropertyCondition]::new($AE::ControlTypeProperty, $ctProp.GetValue($null)))
    }
  }
  if ($conds.Count -eq 0) { return @() }
  $filter = if ($conds.Count -eq 1) { $conds[0] } else { [System.Windows.Automation.AndCondition]::new($conds.ToArray()) }
  $found = $root.FindAll($TS::Descendants, $filter)
  $res = @()
  for ($i = 0; $i -lt $found.Count; $i++) { $res += $found.Item($i) }
  return $res
}

function Handle-Request([hashtable]$req) {
  $act = [string]$req.action
  $hwndVal = [long]$req.hwnd
  $handle = [IntPtr]::new($hwndVal)
  $root = $AE::FromHandle($handle)
  if (-not $root) {
    return @{ ok = $false; error = "No UIA element for hwnd $hwndVal" }
  }

  if ($act -eq 'tree') {
    $maxDepth = if ($null -ne $req.max_depth) { [int]$req.max_depth } else { 4 }
    $maxItems = if ($null -ne $req.max_items) { [int]$req.max_items } else { 120 }
    $nameFilter = if ($req.name_filter) { ([string]$req.name_filter).ToLowerInvariant() } else { '' }
    $includePatterns = [bool]$req.include_patterns

    $items = New-Object System.Collections.Generic.List[object]

    function Walk($el, [int]$depth) {
      if ($items.Count -ge $maxItems -or -not $el) { return }
      $c = $el.Cached
      $elName = try { [string]$c.Name } catch { '' }
      $elAuto = try { [string]$c.AutomationId } catch { '' }
      $elClass = try { [string]$c.ClassName } catch { '' }
      $elType = Get-ShortType $c.ControlType
      $matches = (-not $nameFilter) -or ($elName.ToLowerInvariant().Contains($nameFilter)) -or ($elAuto.ToLowerInvariant().Contains($nameFilter))
      if ($matches) {
        $elEnabled = $false
        try { $elEnabled = [bool]$c.IsEnabled } catch {}
        $elRect = Get-RectObj $c.BoundingRectangle
        $obj = [ordered]@{
          depth = $depth
          type = $elType
          name = $elName
          automation_id = $elAuto
          class_name = $elClass
          enabled = $elEnabled
          rect = $elRect
        }
        if ($includePatterns) {
          $obj['patterns'] = Get-PatternNames $el
        }
        $items.Add([pscustomobject]$obj)
      }
      if ($depth -ge $maxDepth) { return }
      $child = try { $Walker.GetFirstChild($el, $TreeCache) } catch { $null }
      while ($child -and $items.Count -lt $maxItems) {
        Walk $child ($depth + 1)
        $child = try { $Walker.GetNextSibling($child, $TreeCache) } catch { $null }
      }
    }

    $cachedRoot = $root.GetUpdatedCache($TreeCache)
    Walk $cachedRoot 0
    return @{ ok = $true; hwnd = $hwndVal; count = $items.Count; items = $items }
  }

  $name = if ($req.name) { [string]$req.name } else { '' }
  $autoId = if ($req.automation_id) { [string]$req.automation_id } else { '' }
  $ctrlType = if ($req.control_type) { [string]$req.control_type } else { '' }
  $index = if ($null -ne $req.index) { [int]$req.index } else { 0 }

  $matches = Find-Matches $root $name $autoId $ctrlType
  if ($matches.Count -eq 0) {
    return @{ ok = $false; error = 'No matching UIA element found' }
  }
  if ($index -lt 0 -or $index -ge $matches.Count) {
    return @{ ok = $false; error = "Index $index out of range (found $($matches.Count))" }
  }

  $target = $matches[$index]
  $tName = ''
  $tAuto = ''
  $tType = ''
  $tRect = $null
  try { $tName = [string]$target.Current.Name } catch {}
  try { $tAuto = [string]$target.Current.AutomationId } catch {}
  try { $tType = Get-ShortType $target.Current.ControlType } catch {}
  try { $tRect = Get-RectObj $target.Current.BoundingRectangle } catch {}
  $info = @{
    name = $tName
    automation_id = $tAuto
    type = $tType
    rect = $tRect
  }

  if ($act -eq 'invoke') {
    $patObj = $null
    if ($target.TryGetCurrentPattern($IP, [ref]$patObj)) {
      $patObj.Invoke()
      return @{ ok = $true; pattern = 'Invoke'; element = $info; matched = $matches.Count }
    }
    if ($target.TryGetCurrentPattern($TP, [ref]$patObj)) {
      $patObj.Toggle()
      return @{ ok = $true; pattern = 'Toggle'; state = [string]$patObj.Current.ToggleState; element = $info; matched = $matches.Count }
    }
    if ($target.TryGetCurrentPattern($SIP, [ref]$patObj)) {
      $patObj.Select()
      return @{ ok = $true; pattern = 'SelectionItem'; element = $info; matched = $matches.Count }
    }
    if ($target.TryGetCurrentPattern($ECP, [ref]$patObj)) {
      $st = $patObj.Current.ExpandCollapseState
      if ($st -eq 'Collapsed') { $patObj.Expand() } else { $patObj.Collapse() }
      return @{ ok = $true; pattern = 'ExpandCollapse'; element = $info; matched = $matches.Count }
    }
    return @{ ok = $false; error = 'Element supports no invoke/toggle/select/expand pattern'; element = $info }
  }

  if ($act -eq 'set_text') {
    $textVal = if ($null -ne $req.text) { [string]$req.text } else { '' }
    $patObj = $null
    if ($target.TryGetCurrentPattern($VP, [ref]$patObj)) {
      $patObj.SetValue($textVal)
      return @{ ok = $true; pattern = 'Value'; element = $info; matched = $matches.Count }
    }
    return @{ ok = $false; error = 'Element does not support ValuePattern'; element = $info }
  }

  return @{ ok = $false; error = "Unknown action: $act" }
}

if ($Server) {
  while ($null -ne ($line = [Console]::In.ReadLine())) {
    if (-not $line.Trim()) { continue }
    try {
      $parsed = $line | ConvertFrom-Json
      if ($parsed.action -eq 'quit') { break }
      $req = @{}
      foreach ($prop in $parsed.PSObject.Properties) {
        $req[$prop.Name] = $prop.Value
      }
      $res = Handle-Request $req
    } catch {
      $res = @{ ok = $false; error = $_.Exception.Message }
    }
    [Console]::Out.WriteLine(($res | ConvertTo-Json -Depth 5 -Compress))
    [Console]::Out.Flush()
  }
  exit 0
}

$singleReq = @{
  action = $Action
  hwnd = $Hwnd
  name = $Name
  automation_id = $AutomationId
  control_type = $ControlType
  text = $Text
  index = $Index
  max_depth = $MaxDepth
  max_items = $MaxItems
  name_filter = $NameFilter
  include_patterns = $IncludePatterns
}
$singleRes = Handle-Request $singleReq
[Console]::Out.WriteLine(($singleRes | ConvertTo-Json -Depth 5 -Compress))
if (-not $singleRes.ok) { exit 1 }
exit 0
