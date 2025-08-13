Sub SummarizeMonthlyAttendance()
    Dim wsSource As Worksheet, wsOutput As Worksheet
    Dim lastRow As Long, i As Long
    Dim dict As Object, rateDict As Object, hoursDict As Object, overtimeDict As Object
    Dim key As Variant
    Dim empID As String, empName As String
    Dim empDate As Date, monthKey As String
    Dim rowIndex As Long
    Dim rate As Double, inTime As Variant, outTime As Variant
    Dim workedHours As Double
    Dim overtimeDays As Long
    Dim daysWorked As Long
    Dim overtimePay As Double
    Dim philHealth As Double, pagibig1 As Double, pagibig2 As Double

    ' Set worksheets
    Set wsSource = ThisWorkbook.Sheets("SamplePayroll")
    
    ' Create or clear the output sheet
    On Error Resume Next
    Set wsOutput = ThisWorkbook.Sheets("MonthlyAttendance")
    If wsOutput Is Nothing Then
        Set wsOutput = ThisWorkbook.Sheets.Add
        wsOutput.Name = "MonthlyAttendance"
    Else
        wsOutput.Cells.Clear
    End If
    On Error GoTo 0

    ' Initialize dictionaries
    Set dict = CreateObject("Scripting.Dictionary")        ' For days worked
    Set rateDict = CreateObject("Scripting.Dictionary")    ' For rate
    Set hoursDict = CreateObject("Scripting.Dictionary")   ' For hours worked
    Set overtimeDict = CreateObject("Scripting.Dictionary") ' For overtime days
    Dim nightShiftDict As Object
    Set nightShiftDict = CreateObject("Scripting.Dictionary") ' For night shift presence
    Dim holidaySheet As Worksheet
    Dim holidayDates As Object
    Set holidayDates = CreateObject("Scripting.Dictionary")
    
    Set holidaySheet = ThisWorkbook.Sheets("Holidays")
    Dim hRow As Long, hDate As Variant
    
    ' Read holiday dates from column B of the Holidays sheet
    hRow = 2
    Do While Not IsEmpty(holidaySheet.Cells(hRow, 2))
        hDate = holidaySheet.Cells(hRow, 2).Value
        If IsDate(hDate) Then
            holidayDates(CDate(hDate)) = True
        End If
        hRow = hRow + 1
    Loop
    Dim holidayWorkDict As Object
    Set holidayWorkDict = CreateObject("Scripting.Dictionary")


    ' Get last row
    lastRow = wsSource.Cells(wsSource.Rows.Count, "A").End(xlUp).Row

    ' Process each row
    For i = 2 To lastRow
        empID = wsSource.Cells(i, 1).Value
        empName = wsSource.Cells(i, 2).Value
        rate = wsSource.Cells(i, 3).Value

        If Not rateDict.exists(empName) Then
            rateDict(empName) = rate
        End If

        If IsDate(wsSource.Cells(i, 6).Value) Then
            empDate = wsSource.Cells(i, 6).Value
            monthKey = empName & "|" & Format(empDate, "yyyy-mm")

            ' === Count Days Worked ===
            If Not dict.exists(monthKey) Then
                Set dict(monthKey) = CreateObject("Scripting.Dictionary")
            End If
            dict(monthKey)(Format(empDate, "yyyy-mm-dd")) = True

            ' === Compute hours worked ===
            inTime = wsSource.Cells(i, 7).Value
            outTime = wsSource.Cells(i, 8).Value

            If IsDate(empDate) And IsDate(inTime) And IsDate(outTime) Then
                Dim inTimeVal As Date, outTimeVal As Date

                If IsDate(inTime) And IsDate(outTime) Then
                    inTimeVal = CDate(inTime)
                    outTimeVal = CDate(outTime)
                    workedHours = (outTimeVal - inTimeVal) * 24
                Else
                    workedHours = 0
                End If

                If hoursDict.exists(monthKey) Then
                    hoursDict(monthKey) = hoursDict(monthKey) + workedHours
                Else
                    hoursDict(monthKey) = workedHours
                End If

                ' === Count Overtime Days ===
                If (TimeValue(inTime) <= TimeValue("08:15:00") And TimeValue(outTime) >= TimeValue("18:00:00")) _
   Or (TimeValue(inTime) >= TimeValue("20:00:00") And (Hour(outTime) >= 6 Or TimeValue(outTime) <= TimeValue("05:00:00"))) Then
                    If overtimeDict.exists(monthKey) Then
                        overtimeDict(monthKey) = overtimeDict(monthKey) + 1
                    Else
                        overtimeDict(monthKey) = 1
                    End If
                End If
            End If
        End If
        ' === Night Shift check ===
If TimeValue(inTime) >= TimeValue("20:00:00") Then
    nightShiftDict(monthKey) = True
End If
    ' === Holidays Worked ===
If holidayDates.exists(empDate) Then
    If holidayWorkDict.exists(monthKey) Then
        holidayWorkDict(monthKey) = holidayWorkDict(monthKey) + 1
    Else
        holidayWorkDict(monthKey) = 1
    End If
End If

    Next i

    ' Output headers
    wsOutput.Range("A1:S1").Value = Array("Employee Name", "Month", "Days Worked", "Employee ID", "Rate", "Basic Salary", "Total Hours Worked", "Min Expected Hours", "Overtime Days", "Overtime Pay", "PhilHealth", "PAGIBIG 1st", "PAGIBIG 2nd", "Night Shift Pay", "Holidays Worked", "Holiday Pay", "Rest Days Worked", "Rest Day Pay", "WTax")
    rowIndex = 2

    ' Write results
    For Each key In dict.keys
        empName = Split(key, "|")(0)
        monthKey = Split(key, "|")(1)
        empID = ""
        rate = 0

        ' Lookup Employee ID
        For i = 2 To lastRow
            If wsSource.Cells(i, 2).Value = empName Then
                empID = wsSource.Cells(i, 1).Value
                Exit For
            End If
        Next i

        ' Rate
        If rateDict.exists(empName) Then rate = rateDict(empName)


        ' Days worked
        daysWorked = dict(key).Count

        ' Rest Days Worked (Saturdays and Sundays)
        Dim restDaysWorked As Long
        restDaysWorked = 0
        Dim dStr As Variant
        For Each dStr In dict(key).keys
            Dim dVal As Date
            dVal = CDate(dStr)
            If Weekday(dVal, vbSunday) = vbSaturday Or Weekday(dVal, vbSunday) = vbSunday Then
                restDaysWorked = restDaysWorked + 1
            End If
        Next dStr

        ' Hours worked
        workedHours = 0
        If hoursDict.exists(key) Then
            workedHours = hoursDict(key)
        End If

        ' Overtime days
        overtimeDays = 0
        If overtimeDict.exists(key) Then
            overtimeDays = overtimeDict(key)
        End If

        ' Overtime pay
        overtimePay = overtimeDays * rate * 0.25

        ' PhilHealth
        philHealth = (((rate * daysWorked * 12) / 12) * 0.05) / 2 / 2

        ' PAGIBIG
        Dim monthlyRate As Double
        monthlyRate = rate * 30
        If monthlyRate > 5000 Then
            pagibig1 = 100
        Else
            pagibig1 = monthlyRate * 0.02
        End If
        pagibig2 = (monthlyRate * 0.02) - pagibig1
        Dim nightShiftPay As Double
        If nightShiftDict.exists(key) Then
            nightShiftPay = rate * daysWorked * 0.1
        Else
            nightShiftPay = 0
        End If

holidaysWorked = 0
holidayPay = rate * 0.3 * holidaysWorked

        ' Output
        wsOutput.Cells(rowIndex, 1).Value = empName
        wsOutput.Cells(rowIndex, 2).Value = monthKey
        wsOutput.Cells(rowIndex, 3).Value = daysWorked
        wsOutput.Cells(rowIndex, 4).Value = empID
        wsOutput.Cells(rowIndex, 5).Value = rate
        wsOutput.Cells(rowIndex, 6).Value = rate * daysWorked
        wsOutput.Cells(rowIndex, 7).Value = workedHours
        wsOutput.Cells(rowIndex, 8).Value = daysWorked * 8
        wsOutput.Cells(rowIndex, 9).Value = overtimeDays
        wsOutput.Cells(rowIndex, 10).Value = overtimePay
        wsOutput.Cells(rowIndex, 11).Value = philHealth
        wsOutput.Cells(rowIndex, 12).Value = pagibig1
        wsOutput.Cells(rowIndex, 13).Value = pagibig2
        wsOutput.Cells(rowIndex, 14).Value = nightShiftPay
        Dim holidaysWorked As Long
        Dim holidayPay As Double
        holidaysWorked = 0
        If holidayWorkDict.exists(key) Then
            holidaysWorked = holidayWorkDict(key)
        End If
        holidayPay = rate * 0.3 * holidaysWorked
        wsOutput.Cells(rowIndex, 15).Value = holidaysWorked
        wsOutput.Cells(rowIndex, 16).Value = holidayPay

        ' Rest Day Pay
        wsOutput.Cells(rowIndex, 17).Value = restDaysWorked
        wsOutput.Cells(rowIndex, 18).Value = rate * restDaysWorked * 0.3

        ' WTax computation
        Dim annualIncome As Double, wtax As Double
        annualIncome = rate * 365
        If annualIncome <= 250000 Then
            wtax = 0
        ElseIf annualIncome <= 400000 Then
            wtax = (annualIncome - 250000) * 0.15
        ElseIf annualIncome <= 800000 Then
            wtax = 22500 + (annualIncome - 400000) * 0.2
        ElseIf annualIncome <= 2000000 Then
            wtax = 102500 + (annualIncome - 800000) * 0.25
        ElseIf annualIncome <= 8000000 Then
            wtax = 402500 + (annualIncome - 2000000) * 0.3
        Else
            wtax = 2202500 + (annualIncome - 8000000) * 0.35
        End If
        wsOutput.Cells(rowIndex, 19).Value = wtax / 12

        rowIndex = rowIndex + 1
    Next key

    ' Formatting
    wsOutput.Columns("B").NumberFormat = "yyyy-mm"
    wsOutput.Columns("F:P").NumberFormat = "#,##0.00"

    wsOutput.Columns.AutoFit

    MsgBox "Monthly attendance summary completed!", vbInformation
End Sub

