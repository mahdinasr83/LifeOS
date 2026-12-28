export default {
  appName: "LifeOS",
  appTagline: "Personal Life Management System",
  loading: "Loading...",
  nav: {
    dashboard: "Dashboard",
    calendar: "Calendar & Planner",
    tasks: "Tasks",
    goals: "Goals",
    projects: "Projects",
    habits: "Habits",
    notes: "Notes",
    inbox: "Inbox",
    analytics: "Analytics",
    ai: "AI Assistant",
    settings: "Settings"
  },
  topbar: {
    menuToggle: "Menu",
    lock: "Lock",
    logout: "Log out",
    themeLight: "Light",
    themeDark: "Dark",
    switchLang: "فارسی"
  },
  auth: {
    setupTitle: "Set Up Your LifeOS Account",
    setupSubtitle: "Version 1 runs single-user and strictly local-first on your machine.",
    loginTitle: "Sign In to LifeOS",
    loginSubtitle: "Enter your credentials to access your personal workspace.",
    lockTitle: "Session Locked",
    lockSubtitle: "Enter your password to resume.",
    username: "Username",
    displayName: "Display name",
    password: "Password (minimum 8 characters)",
    currentPassword: "Current password",
    newPassword: "New password",
    createAccountBtn: "Create Account & Start",
    loginBtn: "Sign In",
    unlockBtn: "Unlock Session",
    logoutInstead: "Sign out"
  },
  dashboard: {
    welcome: "Welcome",
    systemOk: "Local Service Active",
    systemDegraded: "Check Needed",
    jalaliDate: "Jalali Date",
    gregorianDate: "Gregorian Date",
    localTime: "Tehran Time",
    versions: "App / Schema Version",
    prevDay: "Prev Day",
    today: "Today",
    nextDay: "Next Day",
    customizeWidgets: "Customize Cards",
    saveWidgets: "Save Dashboard Layout",
    quickAddTitle: "Quick Add",
    quickAddTask: "Task",
    quickAddNote: "Note (Inbox)",
    quickAddEvent: "Event",
    quickAddPlaceholder: "Write a title...",
    quickAddBtn: "Add",
    activeTimer: "Active Timer",
    stopTimer: "Stop Timer",
    widgets: {
      day_summary: "Day Summary",
      quick_add: "Quick Add",
      today_tasks: "Today's Tasks",
      today_schedule: "Today's Schedule",
      overdue_tasks: "Overdue Tasks",
      active_goals: "Active Goals",
      active_projects: "Active Projects",
      daily_habits: "Daily Habits",
      upcoming_events: "Upcoming Events",
      ai_suggestions: "AI Suggestions"
    },
    emptyItem: "Nothing here.",
    openAiBtn: "Open AI Assistant",
    completedToday: "Completed Today",
    loggedToday: "Logged Today"
  },
  analytics: {
    title: "Reports, Analytics & Weekly Review",
    periods: {
      daily: "Daily",
      weekly: "Weekly",
      monthly: "Monthly"
    },
    kpis: {
      completedTasks: "Completed Tasks",
      dailyCompletion: "Daily Plan Completion",
      weeklyCompletion: "Weekly Plan Completion",
      overdue: "Overdue Tasks",
      timeLogged: "Total Time Logged",
      goalsAvg: "Avg Goal Progress",
      projectsAvg: "Avg Project Progress",
      habitsAvg: "Habit Adherence (30d)"
    },
    timeByCategory: "Time Spent by Category",
    estVsActual: "Estimated vs Actual Duration",
    comparison: "Previous Period Comparison",
    weeklyReviewTitle: "9-Step Friday Weekly Review Wizard",
    startReviewBtn: "Open / Refresh Current Week Review",
    confirmReviewBtn: "Confirm Next Week Plan",
    reviewConfirmed: "Weekly review confirmed.",
    achievementsTitle: "Motivation & Personal Milestones",
    points: "Points",
    level: "Level"
  },
  backup: {
    title: "Backup & Restore",
    createBtn: "Create Full Backup Now",
    includeAttachments: "Include attachments",
    destType: "Destination type",
    destLocal: "Default local backup folder",
    destExternal: "Custom folder / external drive",
    destCloud: "Cloud sync folder (requires consent)",
    destPath: "Custom destination path",
    cloudConsent: "I consent to transferring backup data to the selected cloud path.",
    verifyBtn: "Verify Integrity",
    restoreBtn: "Restore",
    verifiedOk: "Backup verified cleanly (SHA-256 & SQLite integrity OK).",
    restoredOk: "Backup restored cleanly (pre-restore safety backup created)."
  },
  settings: {
    title: "Settings",
    saveBtn: "Save Settings",
    savedToast: "Settings saved successfully.",
    sections: {
      general: "General & Calendar",
      appearance: "Appearance & Theme",
      menu: "Main Navigation Order & Visibility",
      notifications: "Notifications & Reports",
      security: "Security, Password & Sessions"
    },
    fields: {
      language: "Interface Language",
      langFa: "Persian (RTL)",
      langEn: "English (LTR)",
      timezone: "Timezone",
      calendar: "Default Calendar",
      calJalali: "Jalali (Solar Hijri)",
      calGregorian: "Gregorian",
      weekStart: "Week Starts On",
      weekSat: "Saturday",
      weekSun: "Sunday",
      weekMon: "Monday",
      dateFormat: "Date Format",
      timeFormat: "Time Format",
      theme: "Theme",
      primaryColor: "Primary Accent Color",
      fontSize: "Font Size",
      fontSmall: "Small",
      fontMedium: "Medium",
      fontLarge: "Large",
      autoLockMinutes: "Inactivity Auto-Lock (minutes, 0 = disabled)",
      notifEnabled: "Enable notifications",
      notifSound: "Enable notification sound",
      weeklyReviewDay: "Weekly review day",
      dailyReport: "Daily report",
      weeklyReport: "Weekly report",
      monthlyReport: "Monthly report",
      dailyEnergyDefault: "Default daily energy level"
    },
    menuEditor: {
      moveUp: "Up",
      moveDown: "Down",
      visible: "Show",
      lockedVisible: "Always visible",
      saveMenuBtn: "Save Menu Layout",
      menuSavedToast: "Menu layout saved."
    },
    security: {
      changePasswordTitle: "Change Password",
      changePasswordBtn: "Update Password",
      passwordUpdatedToast: "Password updated successfully.",
      sessionsTitle: "Active Sessions",
      currentBadge: "Current",
      lockedBadge: "Locked",
      revokeBtn: "Revoke",
      revokedToast: "Session revoked."
    }
  },
  calendar: {
    title: "Calendar & Time Planner",
    views: {
      day: "Day",
      week: "Week",
      month: "Month",
      agenda: "Agenda"
    },
    nav: {
      prev: "Prev",
      today: "Today",
      next: "Next"
    },
    actions: {
      newEvent: "+ Event",
      availability: "Availability Rules",
      scheduler: "Scheduling Engine",
      suggestSchedule: "Suggest Schedule",
      checkMissed: "Check Missed Tasks",
      applyApproved: "Approve & Apply",
      addRule: "Add Weekly Rule",
      addException: "Add Temporary Exception",
      createEvent: "Create Event",
      cancel: "Cancel"
    },
    labels: {
      unscheduledTasks: "Unscheduled Tasks (drag onto a day)",
      noUnscheduled: "All open tasks are scheduled.",
      deadlinePrefix: "Due",
      freePrefix: "Free",
      dailyEnergy: "Daily Energy Level",
      energyLow: "Low",
      energyMedium: "Medium",
      energyHigh: "High",
      proposalsTitle: "Schedule Proposals (Requires Confirmation)",
      skippedTitle: "Skipped Tasks",
      noProposals: "No proposals currently available.",
      eventTitle: "Event title",
      startTime: "Start",
      endTime: "End",
      location: "Location",
      fixedEvent: "Fixed event (blocks scheduler)",
      weeklyRules: "Weekly Availability Rules",
      exceptions: "Temporary Exceptions",
      ruleTitle: "Title",
      dayOfWeek: "Day of week",
      availType: "Availability type",
      ruleKind: "Kind",
      allowedCategory: "Allowed category (for Reserved)",
      exceptionDate: "Date (YYYY-MM-DD)",
      reason: "Reason"
    },
    messages: {
      blockMoved: "Time block moved.",
      blockResized: "Time block duration updated.",
      blockCreated: "Task scheduled on calendar.",
      blockDeleted: "Time block removed.",
      eventCreated: "Event created.",
      scheduleApplied: "Approved schedule changes applied."
    }
  },
  tasks: {
    title: "Tasks & Categories",
    newTaskBtn: "+ New Task",
    manageCategoriesBtn: "Manage Categories",
    searchPlaceholder: "Search title or description...",
    allStatuses: "All statuses",
    allPriorities: "All priorities",
    allCategories: "All categories",
    noTasks: "No tasks match the current filters.",
    status: {
      pending: "Pending",
      in_progress: "In Progress",
      completed: "Completed",
      overdue: "Overdue"
    },
    priority: {
      low: "Low",
      medium: "Medium",
      high: "High",
      urgent: "Urgent"
    },
    fields: {
      title: "Task title",
      description: "Description",
      category: "Category",
      priority: "Priority",
      status: "Status",
      plannedStart: "Planned start",
      plannedEnd: "Planned end",
      deadline: "Deadline",
      estimatedMinutes: "Estimated minutes",
      energyLevel: "Energy level",
      tags: "Tags (comma-separated)"
    },
    actions: {
      create: "Create Task",
      cancel: "Cancel",
      complete: "Complete",
      reopen: "Reopen",
      details: "Details",
      delete: "Delete",
      startTimer: "Start Timer",
      stopTimer: "Stop Timer",
      addManualTime: "+ Log Time",
      addSubtask: "Add Subtask",
      addDependency: "Add Prerequisite",
      addReminder: "Add Reminder",
      saveRecurrence: "Save Rule",
      skipOccurrence: "Skip Occurrence",
      clearRecurrence: "Clear Rule",
      addCategory: "Add Category"
    },
    badges: {
      overdue: "Overdue",
      blocked: "Blocked",
      actualTime: "Actual",
      estimated: "Est.",
      minuteShort: "min",
      recurring: "Recurring"
    },
    panels: {
      subtasks: "Subtasks",
      dependencies: "Dependencies",
      reminders: "Reminders",
      recurrence: "Recurrence & History",
      timeLogs: "Time Tracking",
      history: "Change History"
    },
    categories: {
      title: "Life Categories",
      nameFa: "Persian name",
      nameEn: "English name",
      color: "Color",
      description: "Description"
    },
    messages: {
      created: "Task created.",
      deleted: "Task deleted.",
      timerStarted: "Timer started.",
      timerStopped: "Timer stopped and time logged.",
      categoryCreated: "Category created.",
      categoryDeleted: "Category deleted."
    }
  },
  goals: {
    title: "Goals (Short, Mid & Long-Term)",
    newBtn: "+ New Goal",
    allHorizons: "All horizons",
    noItems: "No goals found.",
    horizon: {
      short_term: "Short-term",
      mid_term: "Mid-term",
      long_term: "Long-term"
    },
    status: {
      active: "Active",
      paused: "Paused",
      completed: "Completed",
      archived: "Archived"
    },
    fields: {
      title: "Goal title",
      description: "Description",
      horizon: "Horizon",
      category: "Category",
      parentGoal: "Parent goal (optional)",
      deadline: "Deadline",
      importance: "Importance (1–5)",
      manualProgress: "Manual progress (%)",
      wManual: "Manual weight",
      wTasks: "Tasks weight",
      wMilestones: "Milestones weight"
    },
    labels: {
      milestones: "Milestones",
      linkedTasks: "Linked Tasks",
      linkedProjects: "Linked Projects",
      subGoals: "Sub-goals",
      addMilestone: "Add milestone",
      milestoneWeight: "Weight",
      saveManual: "Update Manual %",
      create: "Create Goal",
      delete: "Delete"
    },
    messages: {
      created: "Goal created.",
      updated: "Goal progress updated.",
      deleted: "Goal deleted."
    }
  },
  projects: {
    title: "Projects (Simple & Advanced)",
    newSimpleBtn: "+ Simple Project",
    newAdvancedBtn: "+ Advanced Project",
    allModes: "All modes",
    noItems: "No projects found.",
    mode: {
      simple: "Simple",
      advanced: "Advanced"
    },
    status: {
      planning: "Planning",
      active: "Active",
      on_hold: "On Hold",
      completed: "Completed",
      archived: "Archived"
    },
    fields: {
      name: "Project name",
      description: "Description",
      category: "Category",
      goal: "Linked goal",
      priority: "Priority",
      status: "Status",
      startDate: "Start date",
      endDate: "End date"
    },
    labels: {
      milestones: "Milestones",
      linkedTasks: "Linked Tasks",
      addMilestone: "Add milestone",
      quickTask: "Add task to project",
      create: "Create Project",
      delete: "Delete"
    },
    messages: {
      created: "Project created.",
      deleted: "Project deleted."
    }
  },
  habits: {
    title: "Habit Tracker",
    newBtn: "+ New Habit",
    noItems: "No habits created yet.",
    types: {
      simple: "Simple (Done / Not Done)",
      quantified: "Quantified (minutes, liters, pages...)"
    },
    freq: {
      daily: "Daily",
      weekly: "Weekly"
    },
    fields: {
      title: "Habit title",
      type: "Measurement type",
      unit: "Unit (e.g. min, liters)",
      targetValue: "Target value",
      frequency: "Frequency",
      targetDays: "Days per week",
      reminderTime: "Reminder time",
      category: "Category"
    },
    labels: {
      streak: "Current streak",
      bestStreak: "Best streak",
      adherence: "30d adherence",
      days: "days",
      checkInToday: "Complete Today",
      doneToday: "Completed Today",
      logValue: "Log Value",
      create: "Create Habit",
      delete: "Delete"
    }
  },
  notes: {
    title: "Notes & Attachments",
    newBtn: "+ New Note",
    searchPlaceholder: "Search title, content, or tags...",
    noItems: "No notes found.",
    fields: {
      title: "Note title",
      content: "Content",
      category: "Category",
      tags: "Tags (comma-separated)",
      linkTask: "Link to task",
      linkProject: "Link to project",
      linkGoal: "Link to goal",
      linkEvent: "Link to event",
      pin: "Pin note"
    },
    labels: {
      attachments: "Attachments",
      uploadFile: "Upload File",
      linkLocalPath: "Link Local File Path",
      preview: "Preview",
      download: "Download",
      create: "Save Note",
      delete: "Delete"
    }
  },
  inbox: {
    title: "Quick Capture Inbox",
    quickPlaceholder: "Capture any task, note, idea, event, or goal without categorizing...",
    captureBtn: "Quick Capture",
    tabs: {
      unprocessed: "Unprocessed",
      converted: "Converted",
      archived: "Archived"
    },
    types: {
      task: "Task",
      note: "Note",
      idea: "Idea",
      event: "Event",
      goal: "Goal"
    },
    labels: {
      convertTo: "Convert to:",
      convertBtn: "Convert",
      archiveBtn: "Archive",
      noItems: "No items here."
    }
  },
  notifications: {
    title: "Notifications & Reminders",
    refresh: "Check",
    markAllRead: "Read All",
    read: "Mark Read",
    empty: "No notifications.",
    companionTitle: "Windows Companion & Notification Channels",
    autostart: "Start Windows Companion automatically on login",
    windowsAlerts: "Native Windows Toast notifications (even after browser closes)",
    leadMinutes: "Event lead reminder (minutes)",
    dailySummaryTime: "Daily summary time",
    savePrefsBtn: "Save Notification & Companion Settings",
    prefsSaved: "Notification preferences saved."
  },
  ai: {
    title: "LifeOS AI Assistant",
    fabLabel: "AI Assistant",
    drawerTitle: "Quick AI Panel",
    openFullPage: "Full Page",
    closeDrawer: "Close",
    statusOffline: "Local / Offline Advisor",
    statusOnline: "Configured",
    quotaLabel: "Today / Month:",
    tabs: {
      chat: "Chat & Suggestions",
      nl: "Natural Language",
      profile: "Memory & Privacy",
      config: "Provider & API Key",
      history: "Request History"
    },
    actions: {
      daily_plan: "Daily Plan",
      weekly_plan: "Weekly Plan",
      reschedule_missed: "Reschedule Missed",
      detect_unrealistic: "Reality Check",
      goals_analysis: "Analyze Goals",
      projects_analysis: "Analyze Projects",
      habits_analysis: "Analyze Habits",
      report: "Smart Report",
      inbox_triage: "Triage Inbox"
    },
    chatPlaceholder: "Ask about your schedule, tasks, or priorities...",
    sendBtn: "Send",
    previewBtn: "Preview Outbound Data",
    previewTitle: "Outbound Payload Preview (Privacy Inspection)",
    nlPlaceholder: "Example: Urgent task prepare presentation tomorrow at 14:30 for 45 min",
    nlParseBtn: "Parse to Confirmation Draft",
    breakdownTitle: "Break Down a Large Task",
    breakdownBtn: "Suggest Subtasks",
    suggestionsTitle: "Confirmation-Gated Suggestions",
    suggestionsEmpty: "No pending AI suggestions.",
    approveBtn: "Approve & Apply",
    rejectBtn: "Reject",
    appliedMsg: "Approved suggestion applied cleanly.",
    rejectedMsg: "Suggestion rejected.",
    profileTitle: "Personal AI Memory & Category Permissions",
    longTermGoals: "Long-term Goals Summary",
    timeConstraints: "Time Constraints & Preferences",
    allowedCategories: "Categories AI Is Allowed to Read",
    dataScopes: "Permitted Data Scopes",
    saveProfileBtn: "Save Memory & Privacy",
    configTitle: "Provider & Encrypted API Key (DPAPI)",
    enabledLabel: "Enable external AI provider requests",
    providerLabel: "Provider",
    modelLabel: "Model",
    baseUrlLabel: "API Base URL (optional)",
    dailyLimitLabel: "Daily Request Limit",
    monthlyBudgetLabel: "Monthly Budget Limit (USD)",
    apiKeyLabel: "API Key (encrypted via Windows DPAPI, never stored in browser)",
    apiKeyPlaceholder: "Enter new API key...",
    saveConfigBtn: "Save AI Config",
    saveKeyBtn: "Save Encrypted Key",
    clearKeyBtn: "Delete Key",
    keySaved: "API key encrypted & stored via Windows DPAPI.",
    keyCleared: "API key removed.",
    historyEmpty: "No AI requests logged yet.",
    settingsSummaryHint: "Full AI privacy controls, preview, and chat are available on the AI Assistant page."
  },
  placeholder: {
    inDevelopment: "Scheduled for an Upcoming Sprint",
    description: "Database tables and navigation routing for this module are ready; full interactive functionality will be built in Sprints 3–10."
  }
};
