/* See LICENSE file for copyright and license details. */

#include <X11/XF86keysym.h>

/* appearance */
static const unsigned int borderpx  = 3;        /* border pixel of windows */
static const unsigned int default_border = 3;   /* to switch back to default border after dynamic border resizing via keybinds */
static const unsigned int snap      = 32;       /* snap pixel */
static const unsigned int gappih    = 0;        /* horiz inner gap between windows */
static const unsigned int gappiv    = 0;        /* vert inner gap between windows */
static const unsigned int gappoh    = 0;        /* horiz outer gap between windows and screen edge */
static const unsigned int gappov    = 0;        /* vert outer gap between windows and screen edge */
static const int smartgaps          = 0;        /* 1 means no outer gap when there is only one window */
static const unsigned int systraypinning = 0;   /* 0: sloppy systray follows selected monitor, >0: pin systray to monitor X */
static const unsigned int systrayspacing = 8;   /* systray spacing */
static const unsigned int systrayiconsize = 20; /* systray icon size in px */
static const int systraypinningfailfirst = 1;   /* 1: if pinning fails,display systray on the 1st monitor,False: display systray on last monitor*/
static const int showsystray        = 1;        /* 0 means no systray */
static const int showbar            = 1;        /* 0 means no bar */
static const int showtab            = showtab_auto;
static const int toptab             = 0;        /* 0 means bottom tab */
static const int floatbar           = 0;        /* 0 makes the bar flush with the screen edge */
static const int topbar             = 1;        /* 0 means bottom bar */
static const int horizpadbar        = 5;
static const int vertpadbar         = 5;
static const int vertpadtab         = 35;
static const int horizpadtabi       = 15;
static const int horizpadtabo       = 15;
static const int scalepreview       = 4;
static const int tag_preview        = 0;        /* 1 means enable, 0 is off */
static const char *upvol[]   = { "/usr/bin/pactl", "set-sink-volume", "0", "+5%",     NULL };
static const char *downvol[] = { "/usr/bin/pactl", "set-sink-volume", "0", "-5%",     NULL };
static const char *mutevol[] = { "/usr/bin/pactl", "set-sink-mute",   "0", "toggle",  NULL };
static const char *light_up[] = { "brightnessctl", "-c", "backlight", "set", "+5%", NULL };
static const char *light_down[] = { "brightnessctl", "-c", "backlight", "set", "5%-", NULL };
static const int new_window_attach_on_end = 0; /*  1 means the new window will attach on the end; 0 means the new window will attach on the front,default is front */
#define ICONSIZE 19   /* icon size */
#define ICONSPACING 8 /* space between icon and title */

static const char *fonts[]          = { "JetBrainsMono Nerd Font Mono:style=Medium:size=10" };
static const char *bariconfonts[]   = { "JetBrainsMono Nerd Font Mono:style=Medium:size=14" };
static const char *barcompactfonts[] = { "JetBrainsMono Nerd Font Mono:style=Medium:size=10" };
static const char *barbatteryfonts[] = { "JetBrainsMono Nerd Font Mono:style=Medium:size=17" };

// theme
#include "themes/tundra.h"

static const char barbg[]           = "#25282D";
static const char barselected[]     = "#353C4B";
static const char baroccupied[]     = "#444F5E";
static const char bartext[]         = "#E6EDF3";
static const char barmuted[]        = "#B8C2D2";
static const char baraccent[]       = "#A8CCFA";

static const char *colors[][3]      = {
    /*                     fg       bg      border */
    [SchemeNorm]       = { gray3,   black,  gray2 },
    [SchemeSel]        = { gray4,   blue,   gray3  },
    [SchemeBar]        = { bartext,   barbg, barbg },
    [SchemeBarMuted]   = { barmuted,  barbg, barbg },
    [SchemeBarAccent]  = { baraccent, barbg, barbg },
    [SchemeBarActive]  = { baraccent, barselected, barbg },
    [SchemeBarOccupied] = { baraccent, baroccupied, barbg },
    [TabSel]           = { blue,    gray2,  black },
    [TabNorm]          = { gray3,   black,  black },
    [SchemeBtnPrev]    = { green,   black,  black },
    [SchemeBtnNext]    = { yellow,  black,  black },
    [SchemeBtnClose]   = { red,     black,  black },
};

/* tagging */
static char *tags[] = { "1", "2", "3", "4", "5", "6" };

#define PANELCMD(action) { "/bin/sh", "-c", "exec \"" KESTRELDESK_DIR "/scripts/session/panel-menu.sh\" " action, NULL }
static const char *lockcmd[]        = PANELCMD("hibernate");

static const char barlogo[] = "";
enum { BarBluetooth, BarWifi, BarAudio, BarPower };
static const char *barcontrols[] = {
    [BarBluetooth] = "", [BarWifi] = "", [BarAudio] = "", [BarPower] = "",
};

static const Rule rules[] = {
    /* xprop(1):
     *	WM_CLASS(STRING) = instance, class
     *	WM_NAME(STRING) = title
     */
    /* class      instance    title       tags mask     iscentered   isfloating   monitor */
    { "Gimp",     NULL,       NULL,       0,            0,           1,           -1 },
    { "Firefox",  NULL,       NULL,       1 << 5,       0,           0,           -1 },
    { "eww",      NULL,       NULL,       0,            0,           1,           -1 },
};

/* layout(s) */
static const float mfact     = 0.50; /* factor of master area size [0.05..0.95] */
static const int nmaster     = 1;    /* number of clients in master area */
static const int resizehints = 0;    /* 1 means respect size hints in tiled resizals */
static const int lockfullscreen = 1; /* 1 will force focus on the fullscreen window */

#define FORCE_VSPLIT 1  /* nrowgrid layout: force two clients to always split vertically */
#include "functions.h"


static const Layout layouts[] = {
    /* symbol     arrange function         bar icon */
    { "[]=",      tile,                    "󰕮" }, /* view-dashboard */
    { "[M]",      monocle,                 "󰹟" }, /* rectangle-outline */
    { "[@]",      spiral,                  "󰕴" }, /* view-quilt */
    { "[\\]",     dwindle,                 "󰹬" }, /* view-compact-outline */
    { "H[]",      deck,                    "󰕬" }, /* view-carousel */
    { "TTT",      bstack,                  "󰕪" }, /* view-agenda */
    { "===",      bstackhoriz,             "󰕭" }, /* view-column */
    { "HHH",      grid,                    "󰕰" }, /* view-grid */
    { "###",      nrowgrid,                "󰕳" }, /* view-module */
    { "---",      horizgrid,               "󰕶" }, /* view-week */
    { ":::",      gaplessgrid,             "󰹫" }, /* view-compact */
    { "|M|",      centeredmaster,          "󰕫" }, /* view-array */
    { ">M>",      centeredfloatingmaster,  "󰹙" }, /* picture-in-picture-top-right */
    { "><>",      NULL,                    "󰹗" }, /* picture-in-picture-bottom-right */
    { NULL,       NULL,                    NULL },
};

/* key definitions */
#define MODKEY Mod1Mask
#define TAGKEYS(KEY,TAG) \
    { MODKEY,                       KEY,      view,           {.ui = 1 << TAG} }, \
    { MODKEY|ControlMask,           KEY,      toggleview,     {.ui = 1 << TAG} }, \
    { MODKEY|ShiftMask,             KEY,      tag,            {.ui = 1 << TAG} }, \
    { MODKEY|ControlMask|ShiftMask, KEY,      toggletag,      {.ui = 1 << TAG} },

/* helper for spawning shell commands in the pre dwm-5.0 fashion */
#define SHCMD(cmd) { .v = (const char*[]){ "/bin/sh", "-c", cmd, NULL } }

/* custom launchers*/
static const char *langcmd[]  = { "/bin/sh", "-c", "exec \"" KESTRELDESK_DIR "/scripts/session/toggle-keyboard.sh\"", NULL };
static const char *screenshotcmd[]  = { "flameshot", "gui", NULL };

/* commands */

static const Key keys[] = {
    /* modifier                         key         function        argument */

    // brightness and audio 
    {0,             XF86XK_AudioLowerVolume,    spawn, {.v = downvol}},
	{0,             XF86XK_AudioMute, spawn,    {.v = mutevol }},
	{0,             XF86XK_AudioRaiseVolume,    spawn, {.v = upvol}},
	{0,				XF86XK_MonBrightnessUp,     spawn,	{.v = light_up}},
	{0,				XF86XK_MonBrightnessDown,   spawn,	{.v = light_down}},
    {0,             XK_F6,                      spawn,    {.v = light_down}},
    {0,             XK_F7,                      spawn,    {.v = light_up}},

    // screenshot fullscreen and cropped
    { 0,                            	XK_Print,   spawn,          {.v = screenshotcmd } },


    { MODKEY,                           XK_c,       spawn,          SHCMD("rofi -show drun") },
    { MODKEY,                           XK_Return,  spawn,          SHCMD("alacritty")},
    { MODKEY|ControlMask,                 XK_u,       togglequicksettings, {0} },
    { MODKEY,                           XK_u,       spawn,          SHCMD("exec alacritty --hold -T 'Mount USB' -e \"" KESTRELDESK_DIR "/scripts/hardware/usb-media.py\" mount") },
    { MODKEY|ShiftMask,               XK_u,       spawn,          SHCMD("exec alacritty --hold -T 'Unmount USB' -e \"" KESTRELDESK_DIR "/scripts/hardware/usb-media.py\" unmount") },
    { MODKEY|ShiftMask,                 XK_t,       spawn,          SHCMD("exec \"" KESTRELDESK_DIR "/scripts/appearance/theme-menu.sh\"") },
    { MODKEY|ShiftMask,                 XK_s,       spawn,          SHCMD("exec \"" KESTRELDESK_DIR "/settings/kestreldesk-settings.py\"") },
    { MODKEY,                           XK_p,       spawn,          SHCMD("exec \"" KESTRELDESK_DIR "/scripts/hardware/displays.sh\"") },
    { ShiftMask,                        XK_space,   spawn,          {.v = langcmd } },


    // toggle stuff
    { MODKEY,                           XK_b,       togglebar,      {0} },
    { MODKEY|ControlMask,               XK_t,       togglegaps,     {0} },
    { MODKEY|ShiftMask,                 XK_space,   togglefloating, {0} },
    { MODKEY,                           XK_f,       togglefullscr,  {0} },

    { MODKEY|ControlMask,               XK_w,       tabmode,        { -1 } },
    { MODKEY,                           XK_j,       focusstack,     {.i = +1 } },
    { MODKEY,                           XK_k,       focusstack,     {.i = -1 } },
    { MODKEY,                           XK_i,       incnmaster,     {.i = +1 } },
    //{ MODKEY,                           XK_d,       incnmaster,     {.i = -1 } },
    { MODKEY,                           XK_d,       spawn,          SHCMD("chromium")},

    // shift view
    { MODKEY,                           XK_Left,    shiftview,      {.i = -1 } },
    { MODKEY,                           XK_Right,   shiftview,      {.i = +1 } },

    // change m,cfact sizes 
    { MODKEY,                           XK_h,       setmfact,       {.f = -0.05} },
    //{ MODKEY,                           XK_l,       setmfact,       {.f = +0.05} },
    { MODKEY, 				XK_l, 	    spawn, 	    {.v = lockcmd} },
    { MODKEY|ShiftMask,                 XK_h,       setcfact,       {.f = +0.25} },
    { MODKEY|ShiftMask,                 XK_l,       setcfact,       {.f = -0.25} },
    { MODKEY|ShiftMask,                 XK_o,       setcfact,       {.f =  0.00} },


    { MODKEY|ShiftMask,                 XK_j,       movestack,      {.i = +1 } },
    { MODKEY|ShiftMask,                 XK_k,       movestack,      {.i = -1 } },
    { MODKEY|ShiftMask,                 XK_Return,  zoom,           {0} },
    { MODKEY,                           XK_Tab,     view,           {0} },

    // overall gaps
    { MODKEY|ControlMask,               XK_i,       incrgaps,       {.i = +1 } },
    { MODKEY|ControlMask,               XK_d,       incrgaps,       {.i = -1 } },

    // inner gaps
    { MODKEY|ShiftMask,                 XK_i,       incrigaps,      {.i = +1 } },
    { MODKEY|ControlMask|ShiftMask,     XK_i,       incrigaps,      {.i = -1 } },

    // outer gaps
    { MODKEY|ControlMask,               XK_o,       incrogaps,      {.i = +1 } },
    { MODKEY|ControlMask|ShiftMask,     XK_o,       incrogaps,      {.i = -1 } },

    // inner+outer hori, vert gaps 
    { MODKEY|ControlMask,               XK_F6,      incrihgaps,     {.i = +1 } },
    { MODKEY|ControlMask|ShiftMask,     XK_F6,      incrihgaps,     {.i = -1 } },
    { MODKEY|ControlMask,               XK_F7,      incrivgaps,     {.i = +1 } },
    { MODKEY|ControlMask|ShiftMask,     XK_F7,      incrivgaps,     {.i = -1 } },
    { MODKEY|ControlMask,               XK_F8,      incrohgaps,     {.i = +1 } },
    { MODKEY|ControlMask|ShiftMask,     XK_F8,      incrohgaps,     {.i = -1 } },
    { MODKEY|ControlMask,               XK_F9,      incrovgaps,     {.i = +1 } },
    { MODKEY|ControlMask|ShiftMask,     XK_F9,      incrovgaps,     {.i = -1 } },

    { MODKEY|ControlMask|ShiftMask,     XK_d,       defaultgaps,    {0} },

    // layout
    { MODKEY,                           XK_t,       setlayout,      {.v = &layouts[0]} },
    { MODKEY|ShiftMask,                 XK_f,       setlayout,      {.v = &layouts[1]} },
    { MODKEY,                           XK_m,       setlayout,      {.v = &layouts[2]} },
    { MODKEY|ControlMask,               XK_g,       setlayout,      {.v = &layouts[10]} },
    { MODKEY|ControlMask|ShiftMask,     XK_t,       setlayout,      {.v = &layouts[13]} },
    { MODKEY,                           XK_space,   setlayout,      {0} },
    { MODKEY|ControlMask,               XK_comma,   cyclelayout,    {.i = -1 } },
    { MODKEY|ControlMask,               XK_period,  cyclelayout,    {.i = +1 } },
    { MODKEY,                           XK_0,       view,           {.ui = ~0 } },
    { MODKEY|ShiftMask,                 XK_0,       tag,            {.ui = ~0 } },
    { MODKEY,                           XK_comma,   focusmon,       {.i = -1 } },
    { MODKEY,                           XK_period,  focusmon,       {.i = +1 } },
    { MODKEY|ShiftMask,                 XK_comma,   tagmon,         {.i = -1 } },
    { MODKEY|ShiftMask,                 XK_period,  tagmon,         {.i = +1 } },

    // change border size
    { MODKEY|ShiftMask,                 XK_minus,   setborderpx,    {.i = -1 } },
    { MODKEY|ShiftMask,                 XK_p,       setborderpx,    {.i = +1 } },
    { MODKEY|ShiftMask,                 XK_w,       setborderpx,    {.i = default_border } },

    // kill dwm
    { MODKEY|ControlMask,               XK_q,       spawn,        SHCMD("killall bar.sh kestreldesk") },

    // kill window
    { MODKEY,                           XK_q,       killclient,     {0} },

    // restart
    { MODKEY|ShiftMask,                 XK_r,       restart,           {0} },

    // hide & restore windows
    { MODKEY,                           XK_e,       spawn,          SHCMD("thunar")},
    //{ MODKEY,                           XK_e,       hidewin,        {0} },
    { MODKEY|ShiftMask,                 XK_e,       restorewin,     {0} },

    TAGKEYS(                            XK_1,                       0)
    TAGKEYS(                            XK_2,                       1)
    TAGKEYS(                            XK_3,                       2)
    TAGKEYS(                            XK_4,                       3)
    TAGKEYS(                            XK_5,                       4)
    TAGKEYS(                            XK_6,                       5)
};

/* button definitions */
/* click can be ClkTagBar, ClkLtSymbol, ClkStatusText, ClkWinTitle, ClkClientWin, or ClkRootWin */
static const Button buttons[] = {
    /* click                event mask      button          function        argument */
    { ClkLtSymbol,          0,              Button1,        setlayout,      {0} },
    { ClkLtSymbol,          0,              Button3,        setlayout,      {.v = &layouts[2]} },
    { ClkWinTitle,          0,              Button2,        zoom,           {0} },
    { ClkStatusText,        0,              Button2,        spawn,          SHCMD("st") },

    /* Keep movemouse? */
    /* { ClkClientWin,         MODKEY,         Button1,        movemouse,      {0} }, */

    /* placemouse options, choose which feels more natural:
    *    0 - tiled position is relative to mouse cursor
    *    1 - tiled position is relative to window center
    *    2 - mouse pointer warps to window center
    *
    * The moveorplace uses movemouse or placemouse depending on the floating state
    * of the selected client. Set up individual keybindings for the two if you want
    * to control these separately (i.e. to retain the feature to move a tiled window
    * into a floating position).
    */
    { ClkClientWin,         MODKEY,         Button1,        moveorplace,    {.i = 0} },
    { ClkClientWin,         MODKEY,         Button2,        togglefloating, {0} },
    { ClkClientWin,         MODKEY,         Button3,        resizemouse,    {0} },
    { ClkClientWin,         ControlMask,    Button1,        dragmfact,      {0} },
    { ClkClientWin,         ControlMask,    Button3,        dragcfact,      {0} },
    { ClkTagBar,            0,              Button1,        view,           {0} },
    { ClkTagBar,            0,              Button3,        toggleview,     {0} },
    { ClkTagBar,            MODKEY,         Button1,        tag,            {0} },
    { ClkTagBar,            MODKEY,         Button3,        toggletag,      {0} },
    { ClkTabBar,            0,              Button1,        focuswin,       {0} },
    { ClkTabBar,            0,              Button1,        focuswin,       {0} },
    { ClkTabPrev,           0,              Button1,        movestack,      { .i = -1 } },
    { ClkTabNext,           0,              Button1,        movestack,      { .i = +1 } },
    { ClkTabClose,          0,              Button1,        killclient,     {0} },
};
