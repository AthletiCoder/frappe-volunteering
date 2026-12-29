package org.sevamrita.mobile.ui

import java.time.LocalDate
import java.time.format.DateTimeFormatter
import java.util.Locale

internal fun timeLeaveHasCategory(type: String): Boolean =
    type in listOf("Privilege Leave", "Casual Leave", "Compensatory Leave", "Leave Without Pay")

internal fun timeLeaveCategory(type: String, category: String): String =
    if (timeLeaveHasCategory(type)) category else "Normal"

/** Leave the server may split into paid and unpaid days before it is sent. */
internal fun timeLeaveUsesBalance(type: String): Boolean = type in listOf("Privilege Leave", "Casual Leave")

/** Work on a day off can lead to more than 10 days without a break. */
internal fun timeRequestAffectsRest(type: String): Boolean = type in listOf("Weekly Off Swap", "Compensatory Credit")

internal fun leaveDays(value: Double): String {
    val number = java.math.BigDecimal.valueOf(value).stripTrailingZeros().toPlainString()
    return if (value == 1.0) "$number day" else "$number days"
}

internal fun shortDate(value: String): String = runCatching {
    LocalDate.parse(value).format(DateTimeFormatter.ofPattern("d MMM yyyy", Locale.ENGLISH))
}.getOrDefault(value)

internal fun longRunText(days: Int, from: String, to: String, limit: Int): String =
    "This would mean $days working days in a row, ${shortDate(from)} to ${shortDate(to)}, without a full day off. The limit is $limit days."

/** Leave rules in the staff guide: fixed-date credits from January 2027, monthly credits before that. */
internal fun leaveRulePoints(earned: Double, casual: Double, monthly: Double, carry: Double): List<Pair<String, String>> {
    fun number(value: Double) = java.math.BigDecimal.valueOf(value).stripTrailingZeros().toPlainString()
    if (earned <= 0 && casual <= 0) return listOf(
        "Leave earned" to "${number(monthly)} days each month (${number(monthly * 12)} days a year).",
        "Carry-forward" to "Up to ${number(carry)} days into the next leave year.")
    return listOf(
        "Earned leave" to "${number(earned)} days a year, a quarter every three months from 1 January. Up to ${number(carry)} days carry into the next year.",
        "Refused earned leave" to "Kept on record and carried into the next year on top of that limit.",
        "Casual leave" to "${number(casual)} days a year, a quarter every three months from 1 January. Unused days end with the year.",
        "Joining during the year" to "On your joining date you get both for the months left in that quarter, counting the joining month in full. Regular credits start with the next quarter.",
        "More than your balance" to "Extra days can only be taken as unpaid leave.",
        "Payment for unused leave" to "Ask in My time on the website to be paid for earned leave above 30 days. Earned leave above ${number(carry)} days at the year end is paid out. When you leave, earned leave you have not used is paid.",
        "Leave book" to "Download your own leave record in My time on the website.")
}

/** Work on a weekly off or paid holiday, from January 2027. */
internal fun dayOffRulePoints(holidayMonths: Int): List<Pair<String, String>> = listOf(
    "Weekly off" to "Double pay for the hours worked, plus a full paid rest day to take within 7 days before or after.",
    "Paid holiday" to "Double pay for a full day, plus a paid day off to take within $holidayMonths months.",
    "Approval" to "Submit a work log for the day. Your manager reviews it, then HR approves the double pay, which is added to that month’s salary.",
    "Rest" to "Nobody should work more than 10 days in a row without a full day off.",
    "Swapped days" to "After an approved swap, your usual weekly off is a normal working day.")
