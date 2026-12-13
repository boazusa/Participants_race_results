@echo off
echo ========================================
echo   Running Testing Framework
echo ========================================
echo.

REM Run the working tests
echo Starting test execution...
echo.
python -m pytest -v --tb=short --color=yes
echo.
echo ========================================
echo   TEST EXECUTION SUMMARY
echo ========================================
echo.

REM Check test results and display appropriate message
if %ERRORLEVEL%==0 (
    echo   ✅ SUCCESS: All tests passed!
    echo   🎉 Testing framework is working perfectly!
    echo   📊 Check the detailed results above for test coverage.
) else (
    echo   ❌ FAILED: Some tests failed!
    echo   🔍 Check the detailed output above for failure details.
    echo   📝 Review the error messages to identify issues.
)

echo.
echo ========================================
echo   Test Statistics
echo ========================================
echo   Exit Code: %ERRORLEVEL%
echo   Timestamp: %date% %time%
echo   Test Framework: pytest
echo   Configuration: tests/pytest.ini
echo.
echo   Available Commands:
echo   - pytest --cov=backend --cov=main_web_app --cov=main_gui_app  (needs pytest-cov)
echo   - pytest -m flask        (web app routes)
echo   - pytest -m gui          (desktop app)
echo   - pytest -m "not gui"    (no display needed)
echo   - pytest test_race_analyzer_new.py -v
echo ========================================
pause
