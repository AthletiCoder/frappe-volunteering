package org.sevamrita.mobile.ui

import org.junit.Assert.*
import org.junit.Test

class TimeLeaveFormRulesTest {
    @Test fun ordinaryLeaveKeepsTheChosenMedicalCategory() {
        for (type in listOf("Privilege Leave", "Casual Leave", "Compensatory Leave", "Leave Without Pay")) {
            assertTrue(timeLeaveHasCategory(type))
            assertEquals("Medical", timeLeaveCategory(type, "Medical"))
        }
    }
    @Test fun parentalAndOptionalLeaveCannotInheritAMedicalCategory() {
        for (type in listOf("Maternity Leave", "Paternity Leave", "Optional Holiday")) {
            assertFalse(timeLeaveHasCategory(type))
            assertEquals("Normal", timeLeaveCategory(type, "Medical"))
        }
    }
    @Test fun onlyPaidLeaveIsCheckedAgainstTheBalance() {
        assertTrue(timeLeaveUsesBalance("Privilege Leave") && timeLeaveUsesBalance("Casual Leave"))
        assertFalse(timeLeaveUsesBalance("Leave Without Pay") || timeLeaveUsesBalance("Weekly Off Swap"))
        assertTrue(timeRequestAffectsRest("Weekly Off Swap") && timeRequestAffectsRest("Compensatory Credit"))
        assertFalse(timeRequestAffectsRest("Casual Leave"))
    }
    @Test fun theGuideFollowsThePolicyInForce() {
        val old = leaveRulePoints(0.0, 0.0, 2.5, 15.0)
        assertEquals("2.5 days each month (30 days a year).", old.first().second)
        val new = leaveRulePoints(20.0, 10.0, 0.0, 45.0).toMap()
        assertTrue(new.getValue("Earned leave").startsWith("20 days a year") && new.getValue("Earned leave").contains("Up to 45 days"))
        assertTrue(new.getValue("Casual leave").startsWith("10 days a year"))
        assertTrue(new.containsKey("Refused earned leave"))
        assertTrue(dayOffRulePoints(2).toMap().getValue("Rest").contains("10 days in a row"))
    }
    @Test fun daysAndDatesReadPlainly() {
        assertEquals("1 day", leaveDays(1.0))
        assertEquals("2.5 days", leaveDays(2.5))
        assertEquals("This would mean 13 working days in a row, 4 Jan 2027 to 16 Jan 2027, without a full day off. The limit is 10 days.",
            longRunText(13, "2027-01-04", "2027-01-16", 10))
    }
}
