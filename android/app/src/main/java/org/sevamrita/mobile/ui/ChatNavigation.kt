package org.sevamrita.mobile.ui

import org.json.JSONObject

/** Native conversations, tasks and daily work destinations. */
enum class ChatView { CONVERSATIONS, CHAT, TASKS, MY_TASKS, TRACKERS, MY_TRACKERS, TRACKER, TASK, SEARCH, MENTIONS, SETTINGS, OUTBOX, WORK_LOGS, WORK_LOG, TIME_LEAVE }

enum class TasksSection { CHATS, WORK_LOGS, TIME_LEAVE }

fun ChatRoute.section(): TasksSection =
    if (view == ChatView.TIME_LEAVE) TasksSection.TIME_LEAVE else if (view in listOf(ChatView.WORK_LOGS, ChatView.WORK_LOG)) TasksSection.WORK_LOGS else TasksSection.CHATS

internal fun JSONObject.canOpenTasksSection(section: TasksSection): Boolean {
    val work = optJSONObject("work_logging")
    val canLog = work?.optBoolean("can_create") == true || work?.optBoolean("can_review_team") == true
    return when (section) {
        TasksSection.CHATS -> optBoolean("chat_access", true)
        TasksSection.WORK_LOGS -> canLog
        TasksSection.TIME_LEAVE -> work?.optBoolean("can_open_time_leave", canLog) ?: canLog
    }
}

/** Saved UI preferences never grant access to a section that is no longer allowed. */
fun tasksStartRoute(savedSection: String?, chatAccess: Boolean, workLogAccess: Boolean, timeLeaveAccess: Boolean = workLogAccess): ChatRoute =
    when {
        timeLeaveAccess && savedSection == TasksSection.TIME_LEAVE.name -> ChatRoute(ChatView.TIME_LEAVE)
        workLogAccess && savedSection == TasksSection.WORK_LOGS.name -> ChatRoute(ChatView.WORK_LOGS)
        chatAccess -> ChatRoute()
        workLogAccess -> ChatRoute(ChatView.WORK_LOGS)
        timeLeaveAccess -> ChatRoute(ChatView.TIME_LEAVE)
        else -> ChatRoute()
    }

data class ChatRoute(val view: ChatView = ChatView.CONVERSATIONS, val room: String = "", val item: String = "") {
    init {
        require((view in listOf(ChatView.CHAT, ChatView.TASKS, ChatView.TRACKERS, ChatView.TRACKER, ChatView.TASK)) == room.isNotBlank())
        require(view == ChatView.WORK_LOG || (view in listOf(ChatView.TRACKER, ChatView.TASK)) == item.isNotBlank())
    }
}

data class ChatNavigation(
    val current: ChatRoute = ChatRoute(),
    val history: List<ChatRoute> = emptyList()
) {
    val canGoBack: Boolean get() = history.isNotEmpty()
    fun navigate(route: ChatRoute): ChatNavigation = if (route == current) this
        else ChatNavigation(route, history + current)
    fun switchSection(section: TasksSection): ChatNavigation = ChatNavigation(
        current = when(section) { TasksSection.WORK_LOGS -> ChatRoute(ChatView.WORK_LOGS); TasksSection.TIME_LEAVE -> ChatRoute(ChatView.TIME_LEAVE); else -> ChatRoute() }
    )
    fun back(): ChatNavigation = if (!canGoBack) this else ChatNavigation(history.last(), history.dropLast(1))
}
