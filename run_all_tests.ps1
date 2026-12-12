# Parsia Compiler - Full Testing Demonstration Script
# Run this script to show failures, successes, and optimizations.

Write-Host "`n=================================================" -ForegroundColor Cyan
Write-Host " TEST 1: Catching a Semantic Error (Failure Case) " -ForegroundColor Cyan
Write-Host "=================================================" -ForegroundColor Cyan
python story_compiler.py demo_error_undeclared.story

Write-Host "`n=================================================" -ForegroundColor Cyan
Write-Host " TEST 2: Catching an Undefined Variable Error     " -ForegroundColor Cyan
Write-Host "=================================================" -ForegroundColor Cyan
python story_compiler.py demo_error_undefined_var.story

Write-Host "`n=================================================" -ForegroundColor Cyan
Write-Host " TEST 3: Compiling a Valid Story successfully     " -ForegroundColor Cyan
Write-Host "=================================================" -ForegroundColor Cyan
python story_compiler.py demo_if.story

Write-Host "`n=================================================" -ForegroundColor Cyan
Write-Host " TEST 4: Full Optimization and Code Gen (Verbose) " -ForegroundColor Cyan
Write-Host "=================================================" -ForegroundColor Cyan
python story_compiler.py demo_simple.story -v

Write-Host "`n=================================================" -ForegroundColor Cyan
Write-Host " TEST 5: Running the Entire Automated Test Suite  " -ForegroundColor Cyan
Write-Host "=================================================" -ForegroundColor Cyan
python test_edge_cases.py

Write-Host "`nAll tests completed. You can now take screenshots of this terminal!" -ForegroundColor Green
