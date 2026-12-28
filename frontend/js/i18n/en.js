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
    sprintNoteTitle: "Development Phase (Sprint 2)",
    sprintNoteBody: "Argon2id authentication, session management, inactivity auto-lock, typed settings, bilingual RTL/LTR switching, and Light/Dark themes are active. Domain modules for tasks, calendar, goals, habits, and notes connect into this shell in subsequent sprints."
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
  placeholder: {
    inDevelopment: "Scheduled for an Upcoming Sprint",
    description: "Database tables and navigation routing for this module are ready; full interactive functionality will be built in Sprints 3–10."
  }
};
