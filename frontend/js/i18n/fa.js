export default {
  appName: "LifeOS",
  appTagline: "سامانه یکپارچه مدیریت زندگی",
  loading: "در حال بارگذاری...",
  nav: {
    dashboard: "داشبورد",
    calendar: "تقویم و برنامه‌ریز",
    tasks: "وظایف",
    goals: "اهداف",
    projects: "پروژه‌ها",
    habits: "عادت‌ها",
    notes: "یادداشت‌ها",
    inbox: "صندوق ورودی",
    analytics: "گزارش‌ها و تحلیل",
    ai: "دستیار هوشمند",
    settings: "تنظیمات"
  },
  topbar: {
    menuToggle: "منو",
    lock: "قفل کردن",
    logout: "خروج",
    themeLight: "حالت روشن",
    themeDark: "حالت تاریک",
    switchLang: "English"
  },
  auth: {
    setupTitle: "راه‌اندازی حساب شخصی LifeOS",
    setupSubtitle: "نسخه اول به‌صورت تک‌کاربره و کاملاً محلی روی سیستم شما اجرا می‌شود.",
    loginTitle: "ورود به LifeOS",
    loginSubtitle: "برای دسترسی به اطلاعات شخصی خود وارد شوید.",
    lockTitle: "نشست قفل شده است",
    lockSubtitle: "برای ادامه کار رمز عبور خود را وارد کنید.",
    username: "نام کاربری",
    displayName: "نام نمایشی",
    password: "رمز عبور (حداقل ۸ کاراکتر)",
    currentPassword: "رمز عبور فعلی",
    newPassword: "رمز عبور جدید",
    createAccountBtn: "ایجاد حساب و شروع",
    loginBtn: "ورود",
    unlockBtn: "بازگشایی نشست",
    logoutInstead: "خروج از حساب"
  },
  dashboard: {
    welcome: "خوش آمدید",
    systemOk: "سرویس محلی فعال",
    systemDegraded: "نیازمند بررسی",
    jalaliDate: "تاریخ شمسی",
    gregorianDate: "تاریخ میلادی",
    localTime: "ساعت تهران",
    versions: "نسخه سامانه / دیتابیس",
    prevDay: "روز قبل",
    today: "امروز",
    nextDay: "روز بعد",
    customizeWidgets: "شخصی‌سازی کارت‌ها",
    saveWidgets: "ذخیره چیدمان داشبورد",
    quickAddTitle: "ثبت سریع",
    quickAddTask: "تسک",
    quickAddNote: "یادداشت (Inbox)",
    quickAddEvent: "رویداد",
    quickAddPlaceholder: "عنوان را بنویسید...",
    quickAddBtn: "ثبت",
    activeTimer: "تایمر فعال",
    stopTimer: "توقف تایمر",
    widgets: {
      day_summary: "خلاصه وضعیت روز",
      quick_add: "ثبت سریع",
      today_tasks: "تسک‌های امروز",
      today_schedule: "برنامه زمانی امروز",
      overdue_tasks: "تسک‌های عقب‌افتاده",
      active_goals: "اهداف فعال",
      active_projects: "پروژه‌های در حال اجرا",
      daily_habits: "عادت‌های روزانه",
      upcoming_events: "رویدادهای نزدیک",
      ai_suggestions: "پیشنهادهای AI"
    },
    emptyItem: "موردی وجود ندارد.",
    openAiBtn: "باز کردن دستیار هوشمند",
    completedToday: "تکمیل امروز",
    loggedToday: "زمان ثبت‌شده امروز"
  },
  analytics: {
    title: "گزارش‌ها، تحلیل عملکرد و مرور هفتگی",
    periods: {
      daily: "روزانه",
      weekly: "هفتگی",
      monthly: "ماهانه"
    },
    kpis: {
      completedTasks: "تسک‌های تکمیل‌شده",
      dailyCompletion: "انجام برنامه روزانه",
      weeklyCompletion: "انجام برنامه هفتگی",
      overdue: "تسک‌های عقب‌افتاده",
      timeLogged: "زمان کل ثبت‌شده",
      goalsAvg: "میانگین پیشرفت اهداف",
      projectsAvg: "میانگین پیشرفت پروژه‌ها",
      habitsAvg: "پایبندی عادت‌ها (۳۰ روز)"
    },
    timeByCategory: "زمان صرف‌شده به تفکیک دسته",
    estVsActual: "اختلاف زمان تخمینی و واقعی",
    comparison: "مقایسه با دوره قبل",
    weeklyReviewTitle: "جادوگر ۹مرحله‌ای مرور هفتگی (جمعه)",
    startReviewBtn: "شروع / بازکردن مرور هفته جاری",
    confirmReviewBtn: "تأیید نهایی برنامه هفته آینده",
    reviewConfirmed: "مرور هفتگی تأیید و ثبت شد.",
    achievementsTitle: "سیستم انگیزشی و دستاوردها",
    points: "امتیاز",
    level: "سطح"
  },
  backup: {
    title: "پشتیبان‌گیری و بازیابی (Backup & Restore)",
    createBtn: "تهیه Backup کامل همین الان",
    includeAttachments: "شامل فایل‌های پیوست",
    destType: "نوع مقصد",
    destLocal: "پوشه محلی پیش‌فرض",
    destExternal: "مسیر / هارد اکسترنال",
    destCloud: "فضای همگام‌سازی ابری (با اجازه کاربر)",
    destPath: "مسیر مقصد دلخواه",
    cloudConsent: "تأیید می‌کنم داده‌های پشتیبان به مسیر ابری انتخاب‌شده منتقل شوند.",
    verifyBtn: "بررسی سلامت",
    restoreBtn: "بازیابی (Restore)",
    verifiedOk: "فایل Backup سالم و تایید شد (SHA-256 & SQLite OK).",
    restoredOk: "بازیابی با موفقیت انجام شد (پشتیبان ایمنی قبل از بازگردانی ذخیره شد)."
  },
  settings: {
    title: "تنظیمات برنامه",
    saveBtn: "ذخیره تنظیمات",
    savedToast: "تنظیمات با موفقیت ذخیره شد.",
    sections: {
      general: "تنظیمات عمومی و تقویم",
      appearance: "ظاهر و تم",
      menu: "چیدمان و نمایش منوی اصلی",
      notifications: "اعلان‌ها و گزارش‌ها",
      security: "امنیت، رمز عبور و نشست‌ها"
    },
    fields: {
      language: "زبان رابط",
      langFa: "فارسی (RTL)",
      langEn: "انگلیسی (LTR)",
      timezone: "منطقه زمانی",
      calendar: "تقویم پیش‌فرض",
      calJalali: "شمسی (جلالی)",
      calGregorian: "میلادی",
      weekStart: "شروع هفته",
      weekSat: "شنبه",
      weekSun: "یکشنبه",
      weekMon: "دوشنبه",
      dateFormat: "قالب تاریخ",
      timeFormat: "قالب ساعت",
      theme: "پوسته ظاهری",
      primaryColor: "رنگ اصلی",
      fontSize: "اندازه قلم",
      fontSmall: "کوچک",
      fontMedium: "متوسط",
      fontLarge: "بزرگ",
      autoLockMinutes: "قفل خودکار پس از عدم فعالیت (دقیقه، ۰ = غیرفعال)",
      notifEnabled: "فعال‌سازی اعلان‌ها",
      notifSound: "پخش صدا برای اعلان‌ها",
      weeklyReviewDay: "روز مرور هفتگی",
      dailyReport: "گزارش روزانه",
      weeklyReport: "گزارش هفتگی",
      monthlyReport: "گزارش ماهانه",
      dailyEnergyDefault: "سطح انرژی پیش‌فرض روزانه"
    },
    menuEditor: {
      moveUp: "بالا",
      moveDown: "پایین",
      visible: "نمایش",
      lockedVisible: "همیشه فعال",
      saveMenuBtn: "ذخیره چیدمان منو",
      menuSavedToast: "چیدمان منو ذخیره شد."
    },
    security: {
      changePasswordTitle: "تغییر رمز عبور",
      changePasswordBtn: "به‌روزرسانی رمز عبور",
      passwordUpdatedToast: "رمز عبور با موفقیت تغییر یافت.",
      sessionsTitle: "نشست‌های فعال",
      currentBadge: "نشست فعلی",
      lockedBadge: "قفل‌شده",
      revokeBtn: "لغو نشست",
      revokedToast: "نشست لغو شد."
    }
  },
  calendar: {
    title: "تقویم و برنامه‌ریز زمانی",
    views: {
      day: "روز",
      week: "هفته",
      month: "ماه",
      agenda: "فهرست"
    },
    nav: {
      prev: "قبلی",
      today: "امروز",
      next: "بعدی"
    },
    actions: {
      newEvent: "+ رویداد",
      availability: "قوانین زمان‌آزاد",
      scheduler: "موتور زمان‌بندی",
      suggestSchedule: "پیشنهاد زمان‌بندی هوشمند",
      checkMissed: "بررسی تسک‌های جاافتاده",
      applyApproved: "تأیید و اعمال پیشنهادها",
      addRule: "افزودن قانون هفتگی",
      addException: "افزودن استثنای موقت",
      createEvent: "ثبت رویداد",
      cancel: "انصراف"
    },
    labels: {
      unscheduledTasks: "تسک‌های بدون زمان‌بندی (به روز دلخواه بکشید)",
      noUnscheduled: "همه تسک‌های باز زمان‌بندی شده‌اند.",
      deadlinePrefix: "موعد",
      freePrefix: "آزاد",
      dailyEnergy: "سطح انرژی روزانه",
      energyLow: "کم",
      energyMedium: "متوسط",
      energyHigh: "زیاد",
      proposalsTitle: "پیشنهادهای موتور زمان‌بندی (نیازمند تأیید شما)",
      skippedTitle: "موارد زمان‌بندی‌نشده",
      noProposals: "پیشنهادی برای نمایش وجود ندارد.",
      eventTitle: "عنوان رویداد",
      startTime: "شروع",
      endTime: "پایان",
      location: "مکان",
      fixedEvent: "رویداد ثابت (مسدود در زمان‌بندی)",
      weeklyRules: "برنامه هفتگی Availability",
      exceptions: "استثناهای موقت (مرخصی / تعطیل)",
      ruleTitle: "عنوان",
      dayOfWeek: "روز هفته",
      availType: "نوع بازه",
      ruleKind: "نوع برنامه",
      allowedCategory: "دسته مجاز (برای Reserved)",
      exceptionDate: "تاریخ میلادی",
      reason: "دلیل"
    },
    messages: {
      blockMoved: "بازه زمانی جابه‌جا شد.",
      blockResized: "مدت زمان بازه تغییر یافت.",
      blockCreated: "تسک روی تقویم قرار گرفت.",
      blockDeleted: "بازه زمانی حذف شد.",
      eventCreated: "رویداد ثبت شد.",
      scheduleApplied: "تغییرات تأییدشده روی برنامه اعمال شدند."
    }
  },
  tasks: {
    title: "مدیریت وظایف و دسته‌بندی‌ها",
    newTaskBtn: "+ تسک جدید",
    manageCategoriesBtn: "مدیریت دسته‌ها",
    searchPlaceholder: "جست‌وجو در عنوان یا توضیحات...",
    allStatuses: "همه وضعیت‌ها",
    allPriorities: "همه اولویت‌ها",
    allCategories: "همه دسته‌ها",
    noTasks: "هنوز تسکی با این فیلتر ثبت نشده است.",
    status: {
      pending: "در انتظار",
      in_progress: "در حال انجام",
      completed: "تکمیل‌شده",
      overdue: "عقب‌افتاده"
    },
    priority: {
      low: "کم",
      medium: "متوسط",
      high: "زیاد",
      urgent: "فوری"
    },
    fields: {
      title: "عنوان تسک",
      description: "توضیحات",
      category: "دسته‌بندی",
      priority: "اولویت",
      status: "وضعیت",
      plannedStart: "شروع برنامه‌ریزی‌شده",
      plannedEnd: "پایان برنامه‌ریزی‌شده",
      deadline: "موعد نهایی (Deadline)",
      estimatedMinutes: "مدت تخمینی (دقیقه)",
      energyLevel: "سطح انرژی",
      tags: "برچسب‌ها (با کاما جدا کنید)"
    },
    actions: {
      create: "ثبت تسک",
      cancel: "انصراف",
      complete: "تکمیل",
      reopen: "بازگشایی",
      details: "جزئیات",
      delete: "حذف",
      startTimer: "شروع تایمر",
      stopTimer: "توقف تایمر",
      addManualTime: "+ ثبت زمان دستی",
      addSubtask: "افزودن زیرتسک",
      addDependency: "افزودن پیش‌نیاز",
      addReminder: "افزودن یادآوری",
      saveRecurrence: "ذخیره تکرار",
      skipOccurrence: "رد کردن نوبت فعلی",
      clearRecurrence: "حذف تکرار",
      addCategory: "افزودن دسته"
    },
    badges: {
      overdue: "عقب‌افتاده",
      blocked: "وابسته به پیش‌نیاز",
      actualTime: "زمان واقعی",
      estimated: "تخمین",
      minuteShort: "دقیقه",
      recurring: "تکرارشونده"
    },
    panels: {
      subtasks: "زیرتسک‌ها",
      dependencies: "وابستگی‌ها (پیش‌نیازها)",
      reminders: "یادآوری‌ها",
      recurrence: "تکرار و تاریخچه اجرا",
      timeLogs: "ثبت زمان",
      history: "تاریخچه تغییرات"
    },
    categories: {
      title: "دسته‌بندی‌های زندگی",
      nameFa: "نام فارسی",
      nameEn: "نام انگلیسی",
      color: "رنگ",
      description: "توضیحات"
    },
    messages: {
      created: "تسک با موفقیت ثبت شد.",
      deleted: "تسک حذف شد.",
      timerStarted: "تایمر تسک شروع شد.",
      timerStopped: "تایمر متوقف و زمان ثبت شد.",
      categoryCreated: "دسته جدید ایجاد شد.",
      categoryDeleted: "دسته حذف شد."
    }
  },
  goals: {
    title: "اهداف (کوتاه‌مدت، میان‌مدت و بلندمدت)",
    newBtn: "+ هدف جدید",
    allHorizons: "همه افق‌ها",
    noItems: "هنوز هدفی ثبت نشده است.",
    horizon: {
      short_term: "کوتاه‌مدت",
      mid_term: "میان‌مدت",
      long_term: "بلندمدت"
    },
    status: {
      active: "فعال",
      paused: "متوقف",
      completed: "تکمیل‌شده",
      archived: "بایگانی"
    },
    fields: {
      title: "عنوان هدف",
      description: "توضیحات",
      horizon: "سطح زمانی",
      category: "دسته‌بندی",
      parentGoal: "هدف والد (اختیاری)",
      deadline: "موعد هدف",
      importance: "وزن اهمیت (۱ تا ۵)",
      manualProgress: "پیشرفت دستی (٪)",
      wManual: "وزن پیشرفت دستی",
      wTasks: "وزن تسک‌ها",
      wMilestones: "وزن Milestoneها"
    },
    labels: {
      milestones: "نقاط عطف (Milestones)",
      linkedTasks: "تسک‌های متصل",
      linkedProjects: "پروژه‌های متصل",
      subGoals: "زیرهدف‌ها",
      addMilestone: "افزودن نقطه عطف",
      milestoneWeight: "وزن",
      saveManual: "ثبت درصد دستی",
      create: "ثبت هدف",
      delete: "حذف"
    },
    messages: {
      created: "هدف با موفقیت ثبت شد.",
      updated: "پیشرفت هدف به‌روزرسانی شد.",
      deleted: "هدف حذف شد."
    }
  },
  projects: {
    title: "مدیریت پروژه‌ها (ساده و پیشرفته)",
    newSimpleBtn: "+ پروژه ساده",
    newAdvancedBtn: "+ پروژه پیشرفته",
    allModes: "همه حالت‌ها",
    noItems: "هنوز پروژه‌ای ثبت نشده است.",
    mode: {
      simple: "ساده",
      advanced: "پیشرفته"
    },
    status: {
      planning: "برنامه‌ریزی",
      active: "در حال اجرا",
      on_hold: "معلق",
      completed: "تکمیل‌شده",
      archived: "بایگانی"
    },
    fields: {
      name: "نام پروژه",
      description: "توضیحات",
      category: "دسته‌بندی",
      goal: "هدف مرتبط",
      priority: "اولویت",
      status: "وضعیت",
      startDate: "تاریخ شروع",
      endDate: "تاریخ پایان"
    },
    labels: {
      milestones: "مراحل پروژه (Milestones)",
      linkedTasks: "تسک‌های پروژه",
      addMilestone: "افزودن مرحله",
      quickTask: "افزودن تسک به پروژه",
      create: "ثبت پروژه",
      delete: "حذف"
    },
    messages: {
      created: "پروژه با موفقیت ایجاد شد.",
      deleted: "پروژه حذف شد."
    }
  },
  habits: {
    title: "ردیاب عادت‌ها (Habit Tracker)",
    newBtn: "+ عادت جدید",
    noItems: "هنوز عادتی ثبت نشده است.",
    types: {
      simple: "ساده (انجام شد / نشد)",
      quantified: "مقداری (مثلاً دقیقه مطالعه، لیتر آب)"
    },
    freq: {
      daily: "روزانه",
      weekly: "هفتگی"
    },
    fields: {
      title: "نام عادت",
      type: "نوع اندازه‌گیری",
      unit: "واحد (مثلاً دقیقه، لیتر)",
      targetValue: "مقدار هدف",
      frequency: "تناوب",
      targetDays: "روز در هفته",
      reminderTime: "ساعت یادآوری",
      category: "دسته‌بندی"
    },
    labels: {
      streak: "استمرار فعلی",
      bestStreak: "بهترین استمرار",
      adherence: "پایبندی ۳۰ روزه",
      days: "روز",
      checkInToday: "ثبت امروز",
      doneToday: "امروز انجام شد",
      logValue: "ثبت مقدار",
      create: "ایجاد عادت",
      delete: "حذف"
    }
  },
  notes: {
    title: "یادداشت‌ها و پیوست‌ها",
    newBtn: "+ یادداشت جدید",
    searchPlaceholder: "جست‌وجو در عنوان، متن یا برچسب...",
    noItems: "هنوز یادداشتی ثبت نشده است.",
    fields: {
      title: "عنوان یادداشت",
      content: "متن یادداشت",
      category: "دسته‌بندی",
      tags: "برچسب‌ها (با کاما)",
      linkTask: "اتصال به تسک",
      linkProject: "اتصال به پروژه",
      linkGoal: "اتصال به هدف",
      linkEvent: "اتصال به رویداد",
      pin: "سنجاق‌کردن یادداشت"
    },
    labels: {
      attachments: "فایل‌های پیوست",
      uploadFile: "آپلود فایل",
      linkLocalPath: "اتصال مسیر محلی فایل",
      preview: "پیش‌نمایش",
      download: "دانلود",
      create: "ذخیره یادداشت",
      delete: "حذف"
    }
  },
  inbox: {
    title: "صندوق ورودی سریع (Inbox)",
    quickPlaceholder: "ثبت سریع ایده، کار، یادداشت یا رویداد بدون دسته‌بندی...",
    captureBtn: "ثبت سریع",
    tabs: {
      unprocessed: "در انتظار بررسی",
      converted: "منتقل‌شده",
      archived: "بایگانی"
    },
    types: {
      task: "تسک",
      note: "یادداشت",
      idea: "ایده",
      event: "رویداد",
      goal: "هدف"
    },
    labels: {
      convertTo: "تبدیل به:",
      convertBtn: "انتقال",
      archiveBtn: "بایگانی",
      noItems: "موردی در این بخش وجود ندارد."
    }
  },
  notifications: {
    title: "اعلان‌ها و یادآوری‌ها",
    refresh: "بررسی",
    markAllRead: "خواندن همه",
    read: "خوانده شد",
    empty: "اعلان جدیدی وجود ندارد.",
    companionTitle: "سرویس ویندوز و تنظیمات دقیق اعلان‌ها",
    autostart: "اجرای خودکار Windows Companion هنگام ورود به ویندوز",
    windowsAlerts: "ارسال اعلان بومی ویندوز (حتی پس از بستن مرورگر)",
    leadMinutes: "یادآوری رویداد (دقیقه قبل)",
    dailySummaryTime: "ساعت خلاصه روزانه",
    savePrefsBtn: "ذخیره تنظیمات اعلان و Companion",
    prefsSaved: "تنظیمات اعلان‌ها ذخیره شد."
  },
  ai: {
    title: "دستیار هوشمند LifeOS",
    fabLabel: "دستیار هوشمند",
    drawerTitle: "دستیار سریع (همه‌جا)",
    openFullPage: "صفحه کامل",
    closeDrawer: "بستن",
    statusOffline: "حالت محلی / آفلاین",
    statusOnline: "متصل و آماده",
    quotaLabel: "مصرف امروز / ماه:",
    tabs: {
      chat: "گفت‌وگو و پیشنهادها",
      nl: "تبدیل متن طبیعی",
      profile: "حافظه و حریم خصوصی",
      config: "اتصال و API Key",
      history: "تاریخچه درخواست‌ها"
    },
    actions: {
      daily_plan: "برنامه امروز",
      weekly_plan: "برنامه هفته",
      reschedule_missed: "جابه‌جایی عقب‌افتاده‌ها",
      detect_unrealistic: "سنجش واقع‌بینانه‌بودن",
      goals_analysis: "تحلیل اهداف",
      projects_analysis: "تحلیل پروژه‌ها",
      habits_analysis: "تحلیل عادت‌ها",
      report: "گزارش هوشمند",
      inbox_triage: "دسته‌بندی Inbox"
    },
    chatPlaceholder: "سؤال یا درخواست برنامه‌ریزی خود را بنویسید...",
    sendBtn: "ارسال به دستیار",
    previewBtn: "پیش‌نمایش داده ارسالی",
    previewTitle: "پیش‌نمایش دقیق اطلاعات ارسالی (کنترل حریم خصوصی)",
    nlPlaceholder: "مثال: فردا ساعت ۱۴ جلسه مهم با تیم مهندسی به مدت ۶۰ دقیقه",
    nlParseBtn: "تبدیل به پیش‌نویس نیازمند تأیید",
    breakdownTitle: "پیشنهاد خردکردن تسک بزرگ",
    breakdownBtn: "خردکردن تسک",
    suggestionsTitle: "پیشنهادهای نیازمند تأیید کاربر",
    suggestionsEmpty: "پیشنهاد در انتظار تأییدی وجود ندارد.",
    approveBtn: "تأیید و اعمال",
    rejectBtn: "رد",
    appliedMsg: "پیشنهاد پس از تأیید شما با موفقیت اعمال شد.",
    rejectedMsg: "پیشنهاد رد شد.",
    profileTitle: "پروفایل شخصی و محدودیت دسته‌بندی",
    longTermGoals: "خلاصه اهداف بلندمدت",
    timeConstraints: "محدودیت‌های زمانی و ترجیحات",
    allowedCategories: "دسته‌های مجاز برای ارسال به AI",
    dataScopes: "بخش‌های مجاز برای اشتراک‌گذاری",
    saveProfileBtn: "ذخیره پروفایل و حریم خصوصی",
    configTitle: "تنظیمات Provider و کلید امن (DPAPI)",
    enabledLabel: "فعال‌سازی ارتباط با سرویس AI",
    providerLabel: "Provider",
    modelLabel: "Model",
    baseUrlLabel: "آدرس API (اختیاری)",
    dailyLimitLabel: "سقف درخواست روزانه",
    monthlyBudgetLabel: "سقف هزینه ماهانه (USD)",
    apiKeyLabel: "API Key (ذخیره رمزنگاری‌شده با Windows DPAPI)",
    apiKeyPlaceholder: "کلید جدید را وارد کنید...",
    saveConfigBtn: "ذخیره تنظیمات AI",
    saveKeyBtn: "ذخیره امن کلید",
    clearKeyBtn: "حذف کلید",
    keySaved: "کلید API با رمزنگاری ویندوز ذخیره شد.",
    keyCleared: "کلید API حذف شد.",
    historyEmpty: "هنوز درخواستی ثبت نشده است.",
    settingsSummaryHint: "تنظیمات کامل حریم خصوصی، حافظه و گفت‌وگو در صفحه دستیار هوشمند نیز در دسترس است."
  },
  placeholder: {
    inDevelopment: "این بخش در مراحل بعدی اسپرینت پیاده‌سازی می‌شود",
    description: "زیرساخت دیتابیس و ناوبری این بخش آماده است و منطق کامل آن مطابق برنامه اسپرینت‌های ۳ تا ۱۰ اضافه خواهد شد."
  }
};
