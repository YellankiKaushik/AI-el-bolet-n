[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [ValidateSet('DraftReady', 'ExecutionFailed', 'SourceWarning', 'RevisionReady', 'EditionPublished', 'PublicationFailed', 'SubscriberDigestQueued', 'SubscriberDeliveryFailed')]
    [string]$Kind
)

$ErrorActionPreference = 'Stop'
$messages = @{
    DraftReady = @('Signal Daily draft ready', 'An unapproved draft is waiting in the private review queue.')
    ExecutionFailed = @('Signal Daily agent needs attention', 'An agent run failed. Open the local dashboard for details.')
    SourceWarning = @('Signal Daily source warning', 'Some configured sources were unavailable. Open the local dashboard for details.')
    RevisionReady = @('Signal Daily revision ready', 'A new unapproved revision is waiting in the editor.')
    EditionPublished = @('Signal Daily published to portfolio', 'The authorized edition passed GitHub and Vercel checks and is public on the portfolio.')
    PublicationFailed = @('Signal Daily portfolio release needs attention', 'An authorized publication is blocked or failed. Open the private dashboard for its release status.')
    SubscriberDigestQueued = @('Signal Daily digest queued', 'The verified public edition was queued for consenting subscribers.')
    SubscriberDeliveryFailed = @('Signal Daily subscriber delivery needs attention', 'The public edition is live, but its subscriber email needs review in Buttondown.')
}

Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing
$icon = New-Object System.Windows.Forms.NotifyIcon
try {
    $icon.Icon = [System.Drawing.SystemIcons]::Information
    $icon.Visible = $true
    $icon.BalloonTipTitle = $messages[$Kind][0]
    $icon.BalloonTipText = $messages[$Kind][1]
    $icon.ShowBalloonTip(5000)
    Start-Sleep -Seconds 6
} finally {
    $icon.Visible = $false
    $icon.Dispose()
}
