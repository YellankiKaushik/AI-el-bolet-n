function Test-TaskPrincipalIsCurrentUser {
    param([string]$UserId)

    if ([string]::IsNullOrWhiteSpace($UserId)) { return $false }
    try {
        $principalSid = if ($UserId -match '^S-') {
            [Security.Principal.SecurityIdentifier]::new($UserId)
        } else {
            [Security.Principal.NTAccount]::new($UserId).Translate(
                [Security.Principal.SecurityIdentifier]
            )
        }
        return $principalSid.Equals([Security.Principal.WindowsIdentity]::GetCurrent().User)
    } catch {
        # An unresolvable principal cannot establish ownership.
        return $false
    }
}
