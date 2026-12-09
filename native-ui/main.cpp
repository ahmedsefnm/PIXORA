#include <QApplication>
#include <QMainWindow>
#include <QWidget>
#include <QFrame>
#include <QLabel>
#include <QLineEdit>
#include <QPushButton>
#include <QComboBox>
#include <QCheckBox>
#include <QScrollArea>
#include <QInputDialog>
#include <QProgressBar>
#include <QSlider>
#include <QSignalBlocker>
#include <QShortcut>
#include <QKeySequence>
#include <QDateTime>
#include <QVBoxLayout>
#include <QHBoxLayout>
#include <QGridLayout>
#include <QStackedWidget>
#include <QStackedLayout>
#include <QGraphicsOpacityEffect>
#include <QPropertyAnimation>
#include <QTimer>
#include <QEvent>
#include <QCursor>
#include <QScreen>
#include <QGuiApplication>
#include <QMouseEvent>
#include <QWindow>
#include <QNetworkAccessManager>
#include <QNetworkRequest>
#include <QNetworkReply>
#include <QJsonDocument>
#include <QJsonObject>
#include <QJsonArray>
#include <QProcess>
#include <QFileInfo>
#include <QClipboard>
#include <QFileDialog>
#include <QDesktopServices>
#include <QStandardPaths>
#include <QIcon>
#include <QPixmap>
#include <QDir>
#include <QPainter>
#include <QRandomGenerator>
#include <QPaintEvent>
#include <QUrl>
#include <QTcpSocket>
#include <QHostAddress>
#include <QSizePolicy>
#include <QEventLoop>
#include <QCoreApplication>
#include <QCryptographicHash>
#include <QMessageAuthenticationCode>
#include <QUuid>
#include <QThread>

class ParticleBackground final : public QWidget {
    struct Orb { QPointF pos, velocity; qreal radius, alpha; };
public:
    explicit ParticleBackground(QWidget *parent=nullptr) : QWidget(parent) {
        setAttribute(Qt::WA_TransparentForMouseEvents);
        auto *timer=new QTimer(this);
        connect(timer,&QTimer::timeout,this,[this]{update();});
        timer->start(33);
    }
    void setDark(bool dark){dark_=dark;update();}
protected:
    void resizeEvent(QResizeEvent *event) override {
        if(orbs_.isEmpty()){
            for(int i=0;i<30;++i){
                const qreal x=QRandomGenerator::global()->generateDouble()*qMax(1,width());
                const qreal y=QRandomGenerator::global()->generateDouble()*qMax(1,height());
                const qreal vx=(QRandomGenerator::global()->generateDouble()-0.5)*0.38;
                const qreal vy=(QRandomGenerator::global()->generateDouble()-0.5)*0.34;
                const qreal radius=1.3+QRandomGenerator::global()->generateDouble()*2.5;
                const qreal alpha=16+QRandomGenerator::global()->generateDouble()*24;
                orbs_.append({QPointF(x,y),QPointF(vx,vy),radius,alpha});
            }
        }
        QWidget::resizeEvent(event);
    }
    void paintEvent(QPaintEvent *) override {
        QPainter p(this);p.setRenderHint(QPainter::Antialiasing);
        p.fillRect(rect(),dark_?QColor("#101116"):QColor("#f3f6fb"));
        const QColor tint=dark_?QColor("#8a5cf6"):QColor("#7040db");
        for(auto &o:orbs_){
            o.pos+=o.velocity;
            if(o.pos.x()<-8)o.pos.setX(width()+8);else if(o.pos.x()>width()+8)o.pos.setX(-8);
            if(o.pos.y()<-8)o.pos.setY(height()+8);else if(o.pos.y()>height()+8)o.pos.setY(-8);
        }
        for(int i=0;i<orbs_.size();++i)for(int j=i+1;j<orbs_.size();++j){
            const qreal dx=orbs_[i].pos.x()-orbs_[j].pos.x(),dy=orbs_[i].pos.y()-orbs_[j].pos.y();
            const qreal d2=dx*dx+dy*dy;
            if(d2<145*145){QPen pen(tint);pen.setWidthF(0.7);pen.setColor(QColor(tint.red(),tint.green(),tint.blue(),dark_?13:18));p.setPen(pen);p.drawLine(orbs_[i].pos,orbs_[j].pos);}
        }
        p.setPen(Qt::NoPen);
        for(const auto &o:orbs_){p.setBrush(QColor(tint.red(),tint.green(),tint.blue(),int(o.alpha)));p.drawEllipse(o.pos,o.radius,o.radius);}
    }
private:
    QVector<Orb> orbs_;bool dark_=true;
};

class MainWindow final : public QMainWindow {
    Q_OBJECT
public:
    MainWindow() {
        setWindowTitle("PIXORA"); setWindowIcon(QIcon(":/icons/app.png")); setWindowFlags(Qt::Window|Qt::FramelessWindowHint); resize(1360, 820); setMinimumSize(1080, 680);
        auto *root = new QWidget;auto *layers=new QStackedLayout(root);layers->setStackingMode(QStackedLayout::StackAll);backdrop_=new ParticleBackground;layers->addWidget(backdrop_);
        auto *content=new QWidget;content->setAttribute(Qt::WA_TranslucentBackground);layers->addWidget(content);layers->setCurrentWidget(content);
        auto *contentLayout=new QVBoxLayout(content);contentLayout->setContentsMargins(0,0,0,0);contentLayout->setSpacing(0);
        titleBar_=new QFrame;titleBar_->setObjectName("titleBar");titleBar_->setFixedHeight(46);titleBar_->setMouseTracking(true);auto *titleLayout=new QHBoxLayout(titleBar_);titleLayout->setContentsMargins(18,0,8,0);titleLayout->setSpacing(8);
        auto *titleMark=new QLabel;titleMark->setPixmap(QPixmap(":/icons/app.png").scaled(26,26,Qt::KeepAspectRatio,Qt::SmoothTransformation));titleLayout->addWidget(titleMark);auto *titleLabel=new QLabel("PIXORA");titleLabel->setStyleSheet("font-size:15px;font-weight:700;letter-spacing:1px");titleLayout->addWidget(titleLabel);titleLayout->addStretch();
        auto *minimizeButton=new QPushButton("—");minimizeButton->setObjectName("windowButton");minimizeButton->setToolTip("Minimize");maxButton_=new QPushButton("□");maxButton_->setObjectName("windowButton");maxButton_->setToolTip("Maximize");auto *closeButton=new QPushButton("×");closeButton->setObjectName("closeButton");closeButton->setToolTip("Close PIXORA");
        for(auto *b:{minimizeButton,maxButton_,closeButton}){b->setFixedSize(42,32);titleLayout->addWidget(b);}connect(minimizeButton,&QPushButton::clicked,this,&QWidget::showMinimized);connect(maxButton_,&QPushButton::clicked,this,[this]{toggleWindowMaximized();});connect(closeButton,&QPushButton::clicked,this,&QWidget::close);contentLayout->addWidget(titleBar_);
        auto *body=new QWidget;auto *row = new QHBoxLayout(body); row->setContentsMargins(0,0,0,0); row->setSpacing(0);contentLayout->addWidget(body,1);
        auto *side = new QFrame; sidePanel_=side; side->setObjectName("side"); side->setFixedWidth(225); auto *sl = new QVBoxLayout(side); sl->setContentsMargins(18,24,18,20); sl->setSpacing(10);
        auto *sectionLabel=new QLabel("WORKSPACE");sectionLabel->setObjectName("muted");sectionLabel->setStyleSheet("font-size:9px;font-weight:700;letter-spacing:1px;padding:4px 8px 6px");sl->addWidget(sectionLabel);
        const QStringList names={"Library","Converter","Integrations","Activity","Settings"};
        const QStringList navIcons={"library.svg","converter.svg","integrations.svg","activity.svg","settings.svg"};
        for(int i=0;i<names.size();++i){ auto *b=new QPushButton(names[i]);b->setIcon(QIcon(":/icons/"+navIcons.at(i)));b->setIconSize(QSize(20,20));b->setObjectName("nav"); b->setProperty("active",i==0); b->setCursor(Qt::PointingHandCursor); sl->addWidget(b); nav_.append(b); connect(b,&QPushButton::clicked,this,[this,i]{navigate(i);}); }
        sl->addStretch();
        auto *ver=new QLabel(QString("Version %1").arg(QString::fromLatin1(APP_VERSION))); ver->setObjectName("muted"); sl->addWidget(ver);
        pages_=new QStackedWidget; pages_->addWidget(libraryPage()); pages_->addWidget(converterPage()); pages_->addWidget(integrationsPage()); pages_->addWidget(activityPage()); pages_->addWidget(settingsPage()); pages_->addWidget(playerPage());
        row->addWidget(side); row->addWidget(pages_,1); setCentralWidget(root);applyTheme(true);
        QApplication::instance()->installEventFilter(this);
        backend_=new QNetworkAccessManager(this);engineProcess_=new QProcess(this); QTimer::singleShot(180,this,[this]{fadeIn();});
        poll_=new QTimer(this); connect(poll_,&QTimer::timeout,this,&MainWindow::refresh); poll_->start(1100); refresh();
    }
    ~MainWindow() override{if(poll_)poll_->stop();stopBackend();}
private:
    QWidget *libraryPage(){ auto *w=new QWidget; auto *l=new QVBoxLayout(w); l->setContentsMargins(34,30,34,28); l->setSpacing(18);
        auto *h=new QHBoxLayout; auto *title=new QLabel("Your library"); title->setStyleSheet("font-size:27px;font-weight:700"); h->addWidget(title); h->addStretch(); status_=new QLabel("Connecting..."); status_->setObjectName("muted"); h->addWidget(status_); l->addLayout(h);
        auto *card=new QFrame; card->setObjectName("card"); auto *cl=new QVBoxLayout(card); cl->setContentsMargins(20,20,20,18); cl->setSpacing(13);
        auto *prompt=new QLabel("Play compatible links directly with the VLC engine"); prompt->setStyleSheet("font-size:16px;font-weight:600"); cl->addWidget(prompt);
        auto *line=new QHBoxLayout; url_=new QLineEdit; url_->setPlaceholderText("Paste a video or page link"); line->addWidget(url_,1); auto *quick=new QPushButton("Play Internally"); quick->setObjectName("accent"); line->addWidget(quick); connect(quick,&QPushButton::clicked,this,[this]{post("quick_play");}); cl->addLayout(line);
        auto *actions=new QHBoxLayout; auto *vlc=new QPushButton("Play in VLC"); auto *download=new QPushButton("Download"); actions->addWidget(vlc);actions->addWidget(download);actions->addStretch();connect(vlc,&QPushButton::clicked,this,[this]{post("vlc_play");});connect(download,&QPushButton::clicked,this,[this]{chooseDownloadFormat();});cl->addLayout(actions); l->addWidget(card);
        auto *tip=new QLabel("For a website that needs its own player, start the video in your browser, then choose Play Internally in the PIXORA extension.");tip->setObjectName("muted");tip->setWordWrap(true);cl->addWidget(tip);
        auto *section=new QLabel("Recent videos"); section->setStyleSheet("font-size:17px;font-weight:600;margin-top:6px"); l->addWidget(section);
        auto *listScroll=new QScrollArea;listScroll->setWidgetResizable(true);listScroll->setFrameShape(QFrame::NoFrame);auto *listBody=new QWidget;list_=new QVBoxLayout(listBody);list_->setContentsMargins(0,0,6,0);list_->setSpacing(8);list_->addStretch();listScroll->setWidget(listBody);l->addWidget(listScroll,1);return w; }
    QWidget *activityPage(){auto *w=new QWidget;auto *l=new QVBoxLayout(w);l->setContentsMargins(34,30,34,28);l->setSpacing(14);auto *head=new QHBoxLayout;auto *title=new QLabel("Activity & Errors");title->setStyleSheet("font-size:27px;font-weight:700");head->addWidget(title);head->addStretch();activityStatus_=new QLabel("Recent playback and download activity");activityStatus_->setObjectName("muted");head->addWidget(activityStatus_);auto *refreshButton=new QPushButton("Refresh");head->addWidget(refreshButton);connect(refreshButton,&QPushButton::clicked,this,[this]{activitySnapshot_.clear();refresh();});l->addLayout(head);auto *hint=new QLabel("Playback failures and their full details stay here so you can review them.");hint->setObjectName("muted");hint->setWordWrap(true);l->addWidget(hint);auto *scroll=new QScrollArea;scroll->setWidgetResizable(true);scroll->setFrameShape(QFrame::NoFrame);auto *body=new QWidget;activityList_=new QVBoxLayout(body);activityList_->setContentsMargins(0,0,6,0);activityList_->setSpacing(8);activityList_->addStretch();scroll->setWidget(body);l->addWidget(scroll,1);return w;}
    QWidget *playerPage(){
        playerPage_=new QWidget;playerLayout_=new QVBoxLayout(playerPage_);playerLayout_->setContentsMargins(26,18,26,20);playerLayout_->setSpacing(12);
        playerHeader_=new QWidget;auto *head=new QHBoxLayout(playerHeader_);head->setContentsMargins(0,0,0,0);auto *title=new QLabel("Now Playing");title->setStyleSheet("font-size:25px;font-weight:700");head->addWidget(title);head->addStretch();playerTitle_=new QLabel("Ready");playerTitle_->setObjectName("muted");playerTitle_->setMaximumWidth(420);playerTitle_->setTextInteractionFlags(Qt::TextSelectableByMouse);head->addWidget(playerTitle_);playerLayout_->addWidget(playerHeader_);
        auto *surface=new QFrame;surface->setObjectName("vlcSurface");surface->setMinimumSize(0,300);surface->setSizePolicy(QSizePolicy::Expanding,QSizePolicy::Expanding);surface->setAttribute(Qt::WA_NativeWindow);surface->setStyleSheet("background:#050509;border-radius:14px");surface->setToolTip("Double-click to toggle full screen");vlcSurface_=surface;playerLayout_->addWidget(surface,1);
        playerControls_=new QFrame;playerControls_->setObjectName("card");playerControlsLayout_=new QVBoxLayout(playerControls_);playerControlsLayout_->setContentsMargins(16,13,16,13);playerControlsLayout_->setSpacing(10);
        auto *timeline=new QHBoxLayout;timeline->setSpacing(10);auto *back=new QPushButton("-10s");auto *forward=new QPushButton("+10s");back->setToolTip("Back 10 seconds (Left Arrow)");forward->setToolTip("Forward 10 seconds (Right Arrow)");playerTime_=new QLabel("00:00 / 00:00");playerTime_->setMinimumWidth(105);playerTime_->setAlignment(Qt::AlignRight|Qt::AlignVCenter);playbackSeek_=new QSlider(Qt::Horizontal);playbackSeek_->setRange(0,1000);playbackSeek_->setEnabled(false);playbackSeek_->setMinimumHeight(24);timeline->addWidget(back);timeline->addWidget(playbackSeek_,1);timeline->addWidget(forward);timeline->addWidget(playerTime_);playerControlsLayout_->addLayout(timeline);
        auto *transport=new QHBoxLayout;transport->setSpacing(7);auto *backLong=new QPushButton("-30s");auto *forwardLong=new QPushButton("+30s");backLong->setToolTip("Back 30 seconds");forwardLong->setToolTip("Forward 30 seconds");auto *stop=new QPushButton("Stop");stop->setToolTip("Stop playback");playPauseButton_=new QPushButton("Play");playPauseButton_->setObjectName("accent");playPauseButton_->setMinimumWidth(112);playPauseButton_->setToolTip("Play or pause (Space)");fullscreenButton_=new QPushButton("Full Screen");fullscreenButton_->setToolTip("Enter full screen (F)");transport->addWidget(backLong);transport->addWidget(back);transport->addWidget(playPauseButton_);transport->addWidget(forward);transport->addWidget(forwardLong);transport->addWidget(stop);transport->addStretch();transport->addWidget(fullscreenButton_);playerControlsLayout_->addLayout(transport);
        playerOptions_=new QWidget;auto *options=new QHBoxLayout(playerOptions_);options->setContentsMargins(0,0,0,0);options->setSpacing(9);muteButton_=new QPushButton("Mute");muteButton_->setToolTip("Mute or unmute (M)");auto *volumeLabel=new QLabel("Volume");volumeLabel->setObjectName("muted");volumeSlider_=new QSlider(Qt::Horizontal);volumeSlider_->setRange(0,100);volumeSlider_->setValue(80);volumeSlider_->setFixedWidth(112);volumeSlider_->setToolTip("Volume (Up / Down arrows)");auto *speedLabel=new QLabel("Speed");speedLabel->setObjectName("muted");speedSetting_=new QComboBox;for(const auto &x:QList<QPair<QString,double>>{{"0.5x",0.5},{"0.75x",0.75},{"1x",1.0},{"1.25x",1.25},{"1.5x",1.5},{"2x",2.0}})speedSetting_->addItem(x.first,x.second);speedSetting_->setCurrentIndex(2);speedSetting_->setToolTip("Playback speed");audioTrackSetting_=new QComboBox;audioTrackSetting_->addItem("Audio track",-1);audioTrackSetting_->setEnabled(false);audioTrackSetting_->setToolTip("Choose an audio track");subtitleTrackSetting_=new QComboBox;subtitleTrackSetting_->addItem("Subtitles",-1);subtitleTrackSetting_->setEnabled(false);subtitleTrackSetting_->setToolTip("Choose subtitles or turn them off");aspectRatioSetting_=new QComboBox;aspectRatioSetting_->addItem("Auto","auto");aspectRatioSetting_->addItem("16:9","16:9");aspectRatioSetting_->addItem("4:3","4:3");aspectRatioSetting_->addItem("21:9","21:9");aspectRatioSetting_->setToolTip("Video aspect ratio");snapshotButton_=new QPushButton("Snapshot");snapshotButton_->setToolTip("Save a PNG frame to your Pictures folder");recordButton_=new QPushButton("Record");recordButton_->setToolTip("Record the current stream to a local file");options->addWidget(volumeLabel);options->addWidget(volumeSlider_);options->addWidget(muteButton_);options->addSpacing(8);options->addWidget(speedLabel);options->addWidget(speedSetting_);options->addWidget(audioTrackSetting_,1);options->addWidget(subtitleTrackSetting_,1);options->addWidget(aspectRatioSetting_);options->addWidget(snapshotButton_);options->addWidget(recordButton_);playerControlsLayout_->addWidget(playerOptions_);
        playerSubtitleTools_=new QWidget;auto *subtitleTools=new QHBoxLayout(playerSubtitleTools_);subtitleTools->setContentsMargins(0,0,0,0);subtitleTools->setSpacing(8);subtitleDelayLabel_=new QLabel("Subtitle delay: 0 ms");subtitleDelayLabel_->setObjectName("muted");auto *delayBack=new QPushButton("-250 ms");auto *delayForward=new QPushButton("+250 ms");delayBack->setToolTip("Move subtitles 250 ms earlier");delayForward->setToolTip("Move subtitles 250 ms later");auto *frameStep=new QPushButton("Next frame");frameStep->setToolTip("Advance one frame (N)");subtitleTools->addWidget(subtitleDelayLabel_);subtitleTools->addWidget(delayBack);subtitleTools->addWidget(delayForward);subtitleTools->addStretch();subtitleTools->addWidget(frameStep);playerControlsLayout_->addWidget(playerSubtitleTools_);
        recordStatus_=new QLabel("Ready");recordStatus_->setObjectName("muted");recordStatus_->setMinimumHeight(18);playerControlsLayout_->addWidget(recordStatus_);playerLayout_->addWidget(playerControls_);
        connect(playPauseButton_,&QPushButton::clicked,this,[this]{playerControl("pause");});connect(stop,&QPushButton::clicked,this,[this]{if(fullscreenMode_)toggleFullscreen();auto o=request("/api/desktop/vlc",{{"action","stop"}});if(o.contains("error")){recordActivity(o.value("error").toString(),true);return;}playerTitle_->setText("Stopped");navigate(0);});connect(back,&QPushButton::clicked,this,[this]{playerControl("seek_relative",{{"seconds",-10}});});connect(forward,&QPushButton::clicked,this,[this]{playerControl("seek_relative",{{"seconds",10}});});connect(backLong,&QPushButton::clicked,this,[this]{playerControl("seek_relative",{{"seconds",-30}});});connect(forwardLong,&QPushButton::clicked,this,[this]{playerControl("seek_relative",{{"seconds",30}});});connect(playbackSeek_,&QSlider::sliderReleased,this,[this]{if(playerDurationMs_>0)playerControl("seek",{{"time_ms",qint64(playbackSeek_->value())*playerDurationMs_/1000}});});connect(playbackSeek_,&QSlider::sliderMoved,this,[this](int value){if(playerDurationMs_>0)playbackSeek_->setToolTip(formatTime(qint64(value)*playerDurationMs_/1000));});connect(volumeSlider_,&QSlider::sliderReleased,this,[this]{playerControl("volume",{{"volume",volumeSlider_->value()}});});connect(muteButton_,&QPushButton::clicked,this,[this]{playerControl("mute",{{"muted",!playerMuted_}});});connect(speedSetting_,QOverload<int>::of(&QComboBox::activated),this,[this](int){playerControl("rate",{{"rate",speedSetting_->currentData().toDouble()}});});connect(audioTrackSetting_,QOverload<int>::of(&QComboBox::activated),this,[this](int i){playerControl("audio_track",{{"track_id",audioTrackSetting_->itemData(i).toInt()}});});connect(subtitleTrackSetting_,QOverload<int>::of(&QComboBox::activated),this,[this](int i){playerControl("subtitle_track",{{"track_id",subtitleTrackSetting_->itemData(i).toInt()}});});connect(aspectRatioSetting_,QOverload<int>::of(&QComboBox::activated),this,[this](int i){playerControl("aspect_ratio",{{"aspect",aspectRatioSetting_->itemData(i).toString()}});});connect(snapshotButton_,&QPushButton::clicked,this,[this]{takePlayerSnapshot();});connect(fullscreenButton_,&QPushButton::clicked,this,[this]{toggleFullscreen();});connect(recordButton_,&QPushButton::clicked,this,[this]{recordInternalStream();});connect(delayBack,&QPushButton::clicked,this,[this]{adjustSubtitleDelay(-250);});connect(delayForward,&QPushButton::clicked,this,[this]{adjustSubtitleDelay(250);});connect(frameStep,&QPushButton::clicked,this,[this]{playerControl("next_frame");});
        auto bindShortcut=[this](const QKeySequence &sequence,auto action){auto *shortcut=new QShortcut(sequence,playerPage_);shortcut->setContext(Qt::WidgetWithChildrenShortcut);connect(shortcut,&QShortcut::activated,this,action);};bindShortcut(QKeySequence(Qt::Key_Space),[this]{playerControl("pause");});bindShortcut(QKeySequence(Qt::Key_Left),[this]{playerControl("seek_relative",{{"seconds",-10}});});bindShortcut(QKeySequence(Qt::Key_Right),[this]{playerControl("seek_relative",{{"seconds",10}});});bindShortcut(QKeySequence(Qt::Key_F),[this]{toggleFullscreen();});bindShortcut(QKeySequence(Qt::Key_M),[this]{playerControl("mute",{{"muted",!playerMuted_}});});bindShortcut(QKeySequence(Qt::Key_N),[this]{playerControl("next_frame");});
        return playerPage_;
    }
    QWidget *converterPage(){
        auto *w=new QWidget;auto *l=new QVBoxLayout(w);l->setContentsMargins(34,30,34,26);l->setSpacing(15);
        auto *title=new QLabel("Media converter");title->setStyleSheet("font-size:27px;font-weight:700");l->addWidget(title);
        auto *subtitle=new QLabel("Convert local video and audio files with flexible quality and size settings.");subtitle->setObjectName("muted");l->addWidget(subtitle);
        auto *card=new QFrame;card->setObjectName("card");auto *form=new QGridLayout(card);form->setContentsMargins(20,20,20,20);form->setHorizontalSpacing(12);form->setVerticalSpacing(13);
        auto label=[&](const QString &text,int row){auto *x=new QLabel(text);x->setObjectName("muted");form->addWidget(x,row,0);};
        label("Source file",0);convertInput_=new QLineEdit;convertInput_->setPlaceholderText("Choose a video or audio file");convertInput_->setReadOnly(true);auto *pick=new QPushButton("Choose file");auto *inputRow=new QHBoxLayout;inputRow->addWidget(convertInput_,1);inputRow->addWidget(pick);auto *inputBox=new QWidget;inputBox->setLayout(inputRow);form->addWidget(inputBox,0,1,1,3);
        label("Save to",1);convertOutputDir_=new QLineEdit(QStandardPaths::writableLocation(QStandardPaths::MoviesLocation));auto *folder=new QPushButton("Browse");auto *folderRow=new QHBoxLayout;folderRow->addWidget(convertOutputDir_,1);folderRow->addWidget(folder);auto *folderBox=new QWidget;folderBox->setLayout(folderRow);form->addWidget(folderBox,1,1,1,3);
        label("Output name",2);convertName_=new QLineEdit;convertName_->setPlaceholderText("converted_video");form->addWidget(convertName_,2,1,1,3);
        label("Format",3);convertFormat_=new QComboBox;for(const auto &x:QStringList{"MP3 - Audio","WAV - Audio","AAC - Audio","FLAC - Audio","M4A - Audio","OGG - Audio","OPUS - Audio","MP4 - Video","MKV - Video","WEBM - Video","MOV - Video","AVI - Video","GIF - Animation"}){QString value=x.section(' ',0,0).toLower();convertFormat_->addItem(x,value);}form->addWidget(convertFormat_,3,1);
        label("Quality",3);convertQuality_=new QComboBox;convertQuality_->addItem("High quality","high");convertQuality_->addItem("Balanced","balanced");convertQuality_->addItem("Smaller file","small");convertQuality_->setCurrentIndex(1);form->addWidget(convertQuality_,3,2);
        label("Resolution",4);convertResolution_=new QComboBox;convertResolution_->addItem("Keep original","original");for(const auto &x:QStringList{"2160p","1440p","1080p","720p","480p","360p"})convertResolution_->addItem(x,x.left(x.size()-1));form->addWidget(convertResolution_,4,1);
        label("Audio bitrate",4);convertBitrate_=new QComboBox;for(const auto &x:QStringList{"64","96","128","192","256","320"})convertBitrate_->addItem(x+" kbps",x);convertBitrate_->setCurrentIndex(3);form->addWidget(convertBitrate_,4,2);
        convertMetadata_=new QCheckBox("Keep file metadata");convertMetadata_->setChecked(true);convertNormalize_=new QCheckBox("Normalize audio volume");form->addWidget(convertMetadata_,5,1);form->addWidget(convertNormalize_,5,2);
        form->setColumnStretch(1,1);form->setColumnStretch(2,1);form->setColumnStretch(3,1);l->addWidget(card);
        auto *statusCard=new QFrame;statusCard->setObjectName("card");auto *sl=new QVBoxLayout(statusCard);sl->setContentsMargins(18,16,18,16);sl->setSpacing(10);convertStatus_=new QLabel("Choose a file and select the output settings.");convertStatus_->setObjectName("muted");sl->addWidget(convertStatus_);convertProgress_=new QProgressBar;convertProgress_->setRange(0,100);convertProgress_->setValue(0);convertProgress_->setTextVisible(true);sl->addWidget(convertProgress_);auto *buttons=new QHBoxLayout;buttons->addStretch();convertOpen_=new QPushButton("Open output folder");convertOpen_->setEnabled(false);convertCancel_=new QPushButton("Cancel");convertCancel_->setEnabled(false);convertStart_=new QPushButton("Convert file");convertStart_->setObjectName("accent");buttons->addWidget(convertOpen_);buttons->addWidget(convertCancel_);buttons->addWidget(convertStart_);sl->addLayout(buttons);l->addWidget(statusCard);l->addStretch();
        connect(pick,&QPushButton::clicked,this,[this]{QString path=QFileDialog::getOpenFileName(this,"Choose a media file",QString(),"Media files (*.mp4 *.mkv *.webm *.mov *.avi *.mp3 *.wav *.aac *.m4a *.flac *.ogg *.opus *.m4v *.wmv);;All files (*)");if(path.isEmpty())return;convertInput_->setText(path);convertName_->setText(QFileInfo(path).completeBaseName()+"_converted");});
        connect(folder,&QPushButton::clicked,this,[this]{QString path=QFileDialog::getExistingDirectory(this,"Choose output folder",convertOutputDir_->text());if(!path.isEmpty())convertOutputDir_->setText(path);});
        connect(convertStart_,&QPushButton::clicked,this,[this]{startConversion();});
        connect(convertCancel_,&QPushButton::clicked,this,[this]{if(!convertId_.isEmpty())request("/api/convert/cancel",QJsonObject{{"id",convertId_}});});
        connect(convertOpen_,&QPushButton::clicked,this,[this]{if(!convertOutputFile_.isEmpty())QDesktopServices::openUrl(QUrl::fromLocalFile(QFileInfo(convertOutputFile_).absolutePath()));});
        connect(convertFormat_,&QComboBox::currentIndexChanged,this,[this]{const QString f=convertFormat_->currentData().toString();const bool audio=QStringList{"mp3","wav","aac","flac","m4a","ogg","opus"}.contains(f);convertResolution_->setEnabled(!audio&&f!="gif");convertQuality_->setEnabled(!audio&&f!="gif");convertBitrate_->setEnabled(f!="gif");convertNormalize_->setEnabled(f!="gif");});
        return w;
    }
    QWidget *integrationsPage(){auto *w=new QWidget;auto *l=new QVBoxLayout(w);l->setContentsMargins(34,30,34,26);l->setSpacing(15);auto *t=new QLabel("Integrations");t->setStyleSheet("font-size:27px;font-weight:700");l->addWidget(t);auto *sub=new QLabel("Connect PIXORA to your private network and add-ons.");sub->setObjectName("muted");l->addWidget(sub);
        auto *card=new QFrame;card->setObjectName("card");auto *cl=new QVBoxLayout(card);cl->setContentsMargins(20,18,20,18);cl->setSpacing(10);auto *name=new QLabel("Tailscale private network");name->setStyleSheet("font-size:17px;font-weight:600");cl->addWidget(name);tailscaleStatus_=new QLabel("Checking Tailscale connection...");tailscaleStatus_->setObjectName("muted");cl->addWidget(tailscaleStatus_);auto *desc=new QLabel("When Tailscale is connected on this PC and your phone, Share links can travel through your private tailnet.");desc->setObjectName("muted");desc->setWordWrap(true);cl->addWidget(desc);auto *row=new QHBoxLayout;auto *copy=new QPushButton("Copy network address");auto *open=new QPushButton("Get Tailscale");row->addWidget(copy);row->addWidget(open);row->addStretch();cl->addLayout(row);connect(copy,&QPushButton::clicked,this,[this]{if(!tailscaleAddress_.isEmpty()){QApplication::clipboard()->setText(tailscaleAddress_);status_->setText("Private network address copied");}else status_->setText("Tailscale is not connected on this PC");});connect(open,&QPushButton::clicked,this,[]{QDesktopServices::openUrl(QUrl("https://tailscale.com/download/windows"));});l->addWidget(card);
        auto *plug=new QFrame;plug->setObjectName("card");auto *pl=new QVBoxLayout(plug);pl->setContentsMargins(20,18,20,18);auto *pt=new QLabel("Plugin folder");pt->setStyleSheet("font-size:16px;font-weight:600");auto *pd=new QLabel("Open the local folder reserved for PIXORA add-ons.");pd->setObjectName("muted");pd->setWordWrap(true);auto *pb=new QPushButton("Open folder");pb->setMaximumWidth(160);pl->addWidget(pt);pl->addWidget(pd);pl->addWidget(pb,0,Qt::AlignLeft);connect(pb,&QPushButton::clicked,this,[this]{if(!pluginPath_.isEmpty())QDesktopServices::openUrl(QUrl::fromLocalFile(pluginPath_));});l->addWidget(plug);l->addStretch();return w;}
    QWidget *settingsPage(){auto *w=new QWidget;auto *outer=new QVBoxLayout(w);outer->setContentsMargins(30,24,30,24);outer->setSpacing(12);auto *title=new QLabel("Settings");title->setStyleSheet("font-size:27px;font-weight:700");outer->addWidget(title);auto *sub=new QLabel("Manage playback, downloads, source access and appearance in one place.");sub->setObjectName("muted");outer->addWidget(sub);auto *scroll=new QScrollArea;scroll->setWidgetResizable(true);scroll->setFrameShape(QFrame::NoFrame);auto *body=new QWidget;auto *layout=new QVBoxLayout(body);layout->setContentsMargins(0,4,6,4);layout->setSpacing(12);
        auto *general=new QFrame;general->setObjectName("card");auto *g=new QGridLayout(general);g->setContentsMargins(16,14,16,14);g->setHorizontalSpacing(12);g->setVerticalSpacing(10);auto label=[&](const QString &s,int r){auto *x=new QLabel(s);x->setObjectName("muted");g->addWidget(x,r,0);};
        label("Video quality",0);qualitySetting_=new QComboBox;for(const auto &x:QStringList{"Best (single file, fastest)","Best (separate video + audio)","1080p","720p","480p","360p","Audio only"})qualitySetting_->addItem(x,x);g->addWidget(qualitySetting_,0,1,1,2);
        label("Download folder",1);downloadFolderSetting_=new QLineEdit;auto *browseDl=new QPushButton("Browse");auto *dlRow=new QHBoxLayout;dlRow->addWidget(downloadFolderSetting_,1);dlRow->addWidget(browseDl);auto *dlBox=new QWidget;dlBox->setLayout(dlRow);g->addWidget(dlBox,1,1,1,2);connect(browseDl,&QPushButton::clicked,this,[this]{QString p=QFileDialog::getExistingDirectory(this,"Choose download folder",downloadFolderSetting_->text());if(!p.isEmpty())downloadFolderSetting_->setText(p);});
        label("VLC path",2);vlcPathSetting_=new QLineEdit;auto *browseVlc=new QPushButton("Browse");auto *vlcRow=new QHBoxLayout;vlcRow->addWidget(vlcPathSetting_,1);vlcRow->addWidget(browseVlc);auto *vlcBox=new QWidget;vlcBox->setLayout(vlcRow);g->addWidget(vlcBox,2,1,1,2);connect(browseVlc,&QPushButton::clicked,this,[this]{QString p=QFileDialog::getOpenFileName(this,"Choose VLC",vlcPathSetting_->text(),"VLC (vlc.exe);;Applications (*.exe)");if(!p.isEmpty())vlcPathSetting_->setText(p);});
        label("Browser cookies",3);browserCookiesSetting_=new QComboBox;browserCookiesSetting_->addItem("Automatic (only when needed)","auto");browserCookiesSetting_->addItem("Off","none");browserCookiesSetting_->addItem("Firefox","firefox");browserCookiesSetting_->addItem("Edge","edge");browserCookiesSetting_->addItem("Chrome","chrome");browserCookiesSetting_->addItem("Brave","brave");browserCookiesSetting_->addItem("Opera","opera");browserCookiesSetting_->addItem("Vivaldi","vivaldi");g->addWidget(browserCookiesSetting_,3,1,1,2);
        auto *cookieNote=new QLabel("Automatic mode uses local sessions only when needed. If Chrome is open, PIXORA retries without cookies first; for sign-in protected videos, fully exit Chrome (including background tasks) or use Firefox / a cookies.txt file. Cookie values stay on this device.");cookieNote->setObjectName("muted");cookieNote->setWordWrap(true);g->addWidget(cookieNote,4,1,1,2);
        label("Cookies file",5);cookiesFileSetting_=new QLineEdit;auto *browseCookie=new QPushButton("Browse");auto *cookieRow=new QHBoxLayout;cookieRow->addWidget(cookiesFileSetting_,1);cookieRow->addWidget(browseCookie);auto *cookieBox=new QWidget;cookieBox->setLayout(cookieRow);g->addWidget(cookieBox,5,1,1,2);connect(browseCookie,&QPushButton::clicked,this,[this]{QString p=QFileDialog::getOpenFileName(this,"Choose cookies file",cookiesFileSetting_->text(),"Cookie files (*.txt);;All files (*)");if(!p.isEmpty())cookiesFileSetting_->setText(p);});layout->addWidget(general);
        auto *downloadOptions=new QFrame;downloadOptions->setObjectName("card");auto *downloadGrid=new QGridLayout(downloadOptions);downloadGrid->setContentsMargins(16,14,16,14);downloadGrid->setHorizontalSpacing(12);downloadGrid->setVerticalSpacing(10);auto *downloadTitle=new QLabel("Download options");downloadTitle->setStyleSheet("font-size:15px;font-weight:600");downloadGrid->addWidget(downloadTitle,0,0,1,3);
        auto *defaultFormatLabel=new QLabel("Default format");defaultFormatLabel->setObjectName("muted");downloadGrid->addWidget(defaultFormatLabel,1,0);defaultDownloadFormatSetting_=new QComboBox;defaultDownloadFormatSetting_->addItem("Ask every time","ask");defaultDownloadFormatSetting_->addItem("Original file","original");for(const auto &f:QStringList{"MP4","MKV","WEBM","MOV","AVI","MP3","WAV","AAC","FLAC","M4A","OGG","OPUS","GIF"})defaultDownloadFormatSetting_->addItem(f,f.toLower());downloadGrid->addWidget(defaultDownloadFormatSetting_,1,1,1,2);
        downloadSubtitlesSetting_=new QCheckBox("Download available subtitles with video files");downloadGrid->addWidget(downloadSubtitlesSetting_,2,0,1,3);auto *languagesLabel=new QLabel("Subtitle languages");languagesLabel->setObjectName("muted");downloadGrid->addWidget(languagesLabel,3,0);subtitleLanguagesSetting_=new QLineEdit;subtitleLanguagesSetting_->setMaxLength(80);subtitleLanguagesSetting_->setPlaceholderText("ar,en or ar.*,en.*");subtitleLanguagesSetting_->setEnabled(false);downloadGrid->addWidget(subtitleLanguagesSetting_,3,1,1,2);connect(downloadSubtitlesSetting_,&QCheckBox::toggled,subtitleLanguagesSetting_,&QWidget::setEnabled);saveThumbnailSetting_=new QCheckBox("Save the video's thumbnail beside downloads");downloadGrid->addWidget(saveThumbnailSetting_,4,0,1,3);auto *downloadHint=new QLabel("Subtitles and thumbnails are optional sidecar files. Language codes are comma-separated.");downloadHint->setObjectName("muted");downloadHint->setWordWrap(true);downloadGrid->addWidget(downloadHint,5,0,1,3);layout->addWidget(downloadOptions);
        auto *look=new QFrame;look->setObjectName("card");auto *a=new QGridLayout(look);a->setContentsMargins(16,14,16,14);a->setHorizontalSpacing(12);a->setVerticalSpacing(10);auto *appearance=new QLabel("Appearance and behavior");appearance->setStyleSheet("font-size:15px;font-weight:600");a->addWidget(appearance,0,0,1,2);auto *themeLabel=new QLabel("Theme");themeLabel->setObjectName("muted");a->addWidget(themeLabel,1,0);themeSetting_=new QComboBox;themeSetting_->addItem("Dark","dark");themeSetting_->addItem("Light","light");a->addWidget(themeSetting_,1,1);auto *accentLabel=new QLabel("Accent color");accentLabel->setObjectName("muted");a->addWidget(accentLabel,1,2);accentSetting_=new QComboBox;accentSetting_->addItem("Blue","#1685e8");accentSetting_->addItem("Violet","#7c5cff");accentSetting_->addItem("Green","#17a673");a->addWidget(accentSetting_,1,3);layout->addWidget(look);auto *sharing=new QFrame;sharing->setObjectName("card");auto *shareLayout=new QVBoxLayout(sharing);shareLayout->setContentsMargins(16,14,16,14);auto *shareTitle=new QLabel("Phone and private network sharing");shareTitle->setStyleSheet("font-size:15px;font-weight:600");shareLayout->addWidget(shareTitle);remoteAccessSetting_=new QCheckBox("Allow phones on Wi-Fi or Tailscale to connect");shareLayout->addWidget(remoteAccessSetting_);pairingPin_=new QLabel("Connection PIN: loading");pairingPin_->setObjectName("muted");pairingPin_->setTextInteractionFlags(Qt::TextSelectableByMouse);shareLayout->addWidget(pairingPin_);auto *shareHint=new QLabel("Remote access is off until you enable it. The PIN is only used to create a private phone session.");shareHint->setObjectName("muted");shareHint->setWordWrap(true);shareLayout->addWidget(shareHint);layout->addWidget(sharing);settingsStatus_=new QLabel("Changes are saved only when you press Save settings.");settingsStatus_->setObjectName("muted");settingsStatus_->setWordWrap(true);layout->addWidget(settingsStatus_);auto *buttons=new QHBoxLayout;buttons->addStretch();auto *reload=new QPushButton("Reload saved settings");buttons->addWidget(reload);auto *save=new QPushButton("Save settings");save->setObjectName("accent");save->setMaximumWidth(180);buttons->addWidget(save);layout->addLayout(buttons);layout->addStretch();scroll->setWidget(body);outer->addWidget(scroll,1);connect(save,&QPushButton::clicked,this,[this]{saveSettings();});connect(reload,&QPushButton::clicked,this,[this]{auto o=request("/api/desktop/state");if(o.isEmpty())settingsStatus_->setText("Could not reload settings. Check that PIXORA is running.");else{loadSettings(o,true);accentColor_=accentSetting_->currentData().toString();applyTheme(themeSetting_->currentData().toString()=="dark");settingsStatus_->setText("Saved settings reloaded.");}});return w;}
    void applyTheme(bool dark){
        darkTheme_=dark;if(backdrop_)backdrop_->setDark(dark);
        const QString bg=dark?"#101116":"#f3f6fb",fg=dark?"#e8eaf0":"#1b2430",muted=dark?"#9298aa":"#687588";
        const QString side=dark?"#15161d":"#ffffff",card=dark?"#191b23":"#ffffff",edge=dark?"#282b36":"#dce3ed";
        const QString field=dark?"#12141b":"#f7f9fc",button=dark?"#20232d":"#eaf0f7",hover=dark?"#2b303c":"#dfe9f4";
        const QString active=dark?"#302540":"#efe5ff",accentText=dark?"#d0b8ff":"#6131c2";
        QString qss="QMainWindow{background:%1;color:%2} QWidget{color:%2;font-family:'Segoe UI';background:transparent} QLabel#muted{color:%3} QLabel#issueText{color:#ff7187} QFrame#titleBar{background:%4;border-bottom:1px solid %6} QPushButton#windowButton{background:transparent;border:0;border-radius:7px;padding:0;font-size:15px} QPushButton#windowButton:hover{background:%9} QPushButton#closeButton{background:transparent;border:0;border-radius:7px;padding:0;font-size:20px} QPushButton#closeButton:hover{background:#c42b1c;color:white} QFrame#side{background:%4;border:0} QFrame#card{background:%5;border:1px solid %6;border-radius:14px} QLineEdit,QComboBox{background:%7;border:1px solid %6;border-radius:10px;padding:10px 12px;color:%2;selection-background-color:#1685e8} QComboBox::drop-down{border:0;width:24px} QComboBox QAbstractItemView{background:%5;color:%2;selection-background-color:%8;border:1px solid %6} QCheckBox{spacing:8px} QCheckBox::indicator{width:16px;height:16px;border-radius:5px;border:1px solid %6;background:%7} QCheckBox::indicator:checked{background:#1685e8;border-color:#1685e8} QPushButton{background:%9;border:1px solid %6;border-radius:10px;padding:10px 15px;color:%2;font-weight:500} QPushButton:hover{background:%10;border-color:%8} QPushButton:pressed{background:%8} QPushButton:disabled{color:%3;background:%7;border-color:%6} QPushButton#accent{background:#1685e8;border-color:#1685e8;color:white;font-weight:600} QPushButton#accent:hover{background:#3298f4;border-color:#3298f4} QPushButton#nav{background:transparent;text-align:left;padding:12px 14px;color:%3;border:0} QPushButton#nav:hover{background:%9;color:%2} QPushButton#nav[active=\"true\"]{background:%11;color:%12;font-weight:600} QPushButton#themeToggle{background:%9;text-align:left;border:1px solid %6} QProgressBar{background:%7;border:0;border-radius:6px;height:12px;text-align:center;color:%3} QProgressBar::chunk{background:#1685e8;border-radius:6px}";
        QString styled=qss.arg(bg).arg(fg).arg(muted).arg(side).arg(card).arg(edge).arg(field).arg(active).arg(button).arg(hover).arg(active).arg(accentText);
        const QString accentHover=accentColor_=="#7c5cff"?"#9279ff":accentColor_=="#17a673"?"#2bbc87":"#3298f4";
        styled.replace("#1685e8",accentColor_).replace("#3298f4",accentHover);setStyleSheet(styled);
    }
    void loadSettings(const QJsonObject &o,bool force=false){
        if(force||!settingsLoaded_){auto set=[&](QComboBox *box,const QString &value){if(box){int i=box->findData(value);if(i>=0)box->setCurrentIndex(i);}};set(qualitySetting_,o.value("quality").toString("Best (single file, fastest)"));set(themeSetting_,o.value("theme").toString("dark"));set(accentSetting_,o.value("accent").toString("#7c5cff"));set(browserCookiesSetting_,o.value("cookies_browser").toString("auto"));set(defaultDownloadFormatSetting_,o.value("default_download_format").toString("ask"));downloadSubtitlesSetting_->setChecked(o.value("download_subtitles").toBool(false));subtitleLanguagesSetting_->setText(o.value("subtitle_languages").toString("ar,en"));saveThumbnailSetting_->setChecked(o.value("save_thumbnail").toBool(false));downloadFolderSetting_->setText(o.value("download_dir").toString());vlcPathSetting_->setText(o.value("vlc").toString());cookiesFileSetting_->setText(o.value("cookies_file").toString());if(remoteAccessSetting_)remoteAccessSetting_->setChecked(o.value("remote_access").toBool(false));settingsLoaded_=true;}
        pluginPath_=o.value("plugin_dir").toString();const QString ip=o.value("tailscale_ip").toString();tailscaleAddress_.clear();const auto links=o.value("share_endpoints").toArray();for(const auto &v:links){const auto e=v.toObject();if(e.value("name").toString()=="Tailscale"){tailscaleAddress_=e.value("url").toString();break;}}if(tailscaleStatus_)tailscaleStatus_->setText(ip.isEmpty()?"Tailscale is not connected on this PC":"Connected · "+ip);
    }
    void saveSettings(){
        QJsonObject d{{"quality",qualitySetting_->currentData().toString()},{"default_download_format",defaultDownloadFormatSetting_->currentData().toString()},
            {"download_subtitles",downloadSubtitlesSetting_->isChecked()},{"subtitle_languages",subtitleLanguagesSetting_->text().trimmed()},
            {"save_thumbnail",saveThumbnailSetting_->isChecked()},{"download_dir",downloadFolderSetting_->text().trimmed()},
            {"vlc",vlcPathSetting_->text().trimmed()},{"cookies_browser",browserCookiesSetting_->currentData().toString()},
            {"cookies_file",cookiesFileSetting_->text().trimmed()},{"theme",themeSetting_->currentData().toString()},
            {"accent",accentSetting_->currentData().toString()},{"remote_access",remoteAccessSetting_->isChecked()}};
        settingsStatus_->setText("Saving settings...");
        auto o=request("/api/desktop/settings",d);if(o.isEmpty()||o.contains("error")){const QString message=o.value("error").toString("Could not save settings. Check the connection and try again.");settingsStatus_->setText(message);recordActivity(message,true);return;}
        accentColor_=accentSetting_->currentData().toString();applyTheme(themeSetting_->currentData().toString()=="dark");themeLoaded_=true;settingsStatus_->setText("Settings saved successfully.");recordActivity("Settings saved successfully.");
    }
    void chooseDownloadFormat(bool selectedStream=false){
        const QStringList labels={"Original","MP4","MKV","WEBM","MOV","AVI","MP3","WAV","AAC","FLAC","M4A","OGG","OPUS","GIF"};bool ok=false;
        const QString preferred=defaultDownloadFormatSetting_?defaultDownloadFormatSetting_->currentData().toString():"ask";if(preferred!="ask"){post("download",selectedStream,preferred=="original"?QString():preferred);return;}
        const QString choice=QInputDialog::getItem(this,"Download options","Save as",labels,0,false,&ok);if(!ok)return;
        post("download",selectedStream,choice=="Original"?QString():choice.toLower());
    }
    void clearItems(QVBoxLayout *layout){while(layout&&layout->count()){auto *item=layout->takeAt(0);if(item->widget())delete item->widget();delete item;}}
    void recordActivity(const QString &message,bool error=false){activityMessages_.prepend((error?"Error · ":"Done · ")+message);while(activityMessages_.size()>20)activityMessages_.removeLast();activitySnapshot_.clear();if(activityStatus_)activityStatus_->setText(activityMessages_.first());}
    void runItemAction(const QString &id,const QString &action,const QString &format=QString()){
        QJsonObject data{{"id",id},{"action",action}};if(!format.isEmpty())data.insert("download_format",format);
        auto o=request("/api/action",data);
        if(o.isEmpty()||o.contains("error")){const QString message=o.value("error").toString("The action could not reach PIXORA.");recordActivity(message,true);if(status_)status_->setText("Action failed · see Activity");return;}
        recordActivity(action=="remove"?"Item removed.":action=="quick_play"?"Opening the internal player...":action=="play"?"Opening VLC...":"Download started.");
        if(action=="quick_play")navigate(5);
    }
    void downloadItem(const QString &id){
        const QStringList labels={"Original","MP4","MKV","WEBM","MOV","AVI","MP3","WAV","AAC","FLAC","M4A","OGG","OPUS","GIF"};bool ok=false;
        const QString preferred=defaultDownloadFormatSetting_?defaultDownloadFormatSetting_->currentData().toString():"ask";if(preferred!="ask"){runItemAction(id,"download",preferred=="original"?QString():preferred);return;}
        const QString choice=QInputDialog::getItem(this,"Download options","Save as",labels,0,false,&ok);if(!ok)return;
        runItemAction(id,"download",choice=="Original"?QString():choice.toLower());
    }
    void shareItem(const QString &id){
        const auto o=request("/api/share?id="+id);if(o.isEmpty()||o.contains("error")){activityStatus_->setText(o.value("error").toString("Could not create a share link."));return;}
        const auto links=o.value("share_links").toArray();QStringList options;
        for(const auto &value:links){const auto endpoint=value.toObject();options.append(endpoint.value("name").toString()+" ("+QUrl(endpoint.value("url").toString()).host()+")");}
        if(options.isEmpty()){activityStatus_->setText("No share address is available.");return;}
        bool ok=true;QString choice=options.first();if(options.size()>1)choice=QInputDialog::getItem(this,"Share video","Choose a network",options,0,false,&ok);if(!ok)return;
        const int index=options.indexOf(choice);QApplication::clipboard()->setText(links.at(qMax(0,index)).toObject().value("url").toString());activityStatus_->setText("Share link copied.");
    }
    void renderLibrary(const QJsonArray &items){
        const QString snapshot=QString::fromUtf8(QJsonDocument(items).toJson(QJsonDocument::Compact));if(snapshot==librarySnapshot_)return;librarySnapshot_=snapshot;clearItems(list_);
        if(items.isEmpty()){auto *empty=new QLabel("No saved videos yet. Paste a link above or send one from the browser extension.");empty->setObjectName("muted");empty->setWordWrap(true);list_->addWidget(empty);list_->addStretch();return;}
        for(const auto &value:items){const auto item=value.toObject();const QString id=item.value("id").toString();auto *card=new QFrame;card->setObjectName("card");auto *layout=new QVBoxLayout(card);layout->setContentsMargins(14,11,14,11);layout->setSpacing(7);
            auto *head=new QHBoxLayout;auto *title=new QLabel(item.value("title").toString("Video"));title->setStyleSheet("font-weight:600");title->setWordWrap(true);head->addWidget(title,1);auto *source=new QLabel(item.value("source").toString());source->setObjectName("muted");head->addWidget(source);layout->addLayout(head);
            const QString error=item.value("error").toString();auto *state=new QLabel(error.isEmpty()?item.value("status").toString("Ready"):"Error · "+item.value("status").toString());state->setObjectName(error.isEmpty()?"muted":"issueText");state->setWordWrap(true);layout->addWidget(state);
            if(item.value("progress").toInt()>0&&item.value("progress").toInt()<100){auto *progress=new QProgressBar;progress->setRange(0,100);progress->setValue(item.value("progress").toInt());layout->addWidget(progress);}
            auto *buttons=new QHBoxLayout;auto *internal=new QPushButton("Play Internally");internal->setObjectName("accent");auto *vlc=new QPushButton("Play in VLC");auto *download=new QPushButton("Download");auto *share=new QPushButton("Share");auto *remove=new QPushButton("Remove");buttons->addWidget(internal);buttons->addWidget(vlc);buttons->addWidget(download);buttons->addWidget(share);buttons->addStretch();buttons->addWidget(remove);layout->addLayout(buttons);
            connect(internal,&QPushButton::clicked,this,[this,id]{runItemAction(id,"quick_play");});connect(vlc,&QPushButton::clicked,this,[this,id]{runItemAction(id,"play");});connect(download,&QPushButton::clicked,this,[this,id]{downloadItem(id);});connect(share,&QPushButton::clicked,this,[this,id]{shareItem(id);});connect(remove,&QPushButton::clicked,this,[this,id]{runItemAction(id,"remove");});list_->addWidget(card);
        }list_->addStretch();
    }
    void renderActivity(const QJsonArray &items,const QJsonObject &conversion){
        QJsonArray messages;for(const auto &message:activityMessages_)messages.append(message);QJsonObject snap{{"items",items},{"conversion",conversion},{"messages",messages}};const QString snapshot=QString::fromUtf8(QJsonDocument(snap).toJson(QJsonDocument::Compact));if(snapshot==activitySnapshot_)return;activitySnapshot_=snapshot;clearItems(activityList_);int errors=0;
        if(items.isEmpty()&&conversion.isEmpty()&&activityMessages_.isEmpty()){auto *empty=new QLabel("No activity yet. Videos and downloads will appear here.");empty->setObjectName("muted");activityList_->addWidget(empty);activityList_->addStretch();activityStatus_->setText("No recent activity");return;}
        for(const auto &message:activityMessages_){const QString text=message;const bool failed=text.startsWith("Error · ");if(failed)++errors;auto *card=new QFrame;card->setObjectName("card");auto *layout=new QVBoxLayout(card);layout->setContentsMargins(14,11,14,11);auto *label=new QLabel(text);label->setObjectName(failed?"issueText":"muted");label->setWordWrap(true);label->setTextInteractionFlags(Qt::TextSelectableByMouse);layout->addWidget(label);activityList_->addWidget(card);}
        if(!conversion.isEmpty()){const QString state=conversion.value("status").toString();const QString detail=conversion.value("error").toString();const bool failed=state=="error"||!detail.isEmpty();if(failed)++errors;auto *card=new QFrame;card->setObjectName("card");auto *layout=new QVBoxLayout(card);layout->setContentsMargins(14,11,14,11);auto *title=new QLabel("Media conversion");title->setStyleSheet("font-weight:600");layout->addWidget(title);auto *summary=new QLabel(failed?detail:conversion.value("message").toString(state));summary->setObjectName(failed?"issueText":"muted");summary->setWordWrap(true);layout->addWidget(summary);activityList_->addWidget(card);}
        for(int i=0;i<qMin(items.size(),50);++i){const auto item=items.at(i).toObject();const QString error=item.value("error").toString();if(!error.isEmpty())++errors;auto *card=new QFrame;card->setObjectName("card");auto *layout=new QVBoxLayout(card);layout->setContentsMargins(14,11,14,11);layout->setSpacing(6);auto *title=new QLabel(item.value("title").toString("Video"));title->setStyleSheet("font-weight:600");title->setWordWrap(true);layout->addWidget(title);auto *state=new QLabel(item.value("source").toString()+" · "+(error.isEmpty()?item.value("status").toString("Ready"):"Playback or download error"));state->setObjectName(error.isEmpty()?"muted":"issueText");layout->addWidget(state);
            if(!error.isEmpty()){auto *details=new QLabel(error);details->setObjectName("issueText");details->setWordWrap(true);details->setTextInteractionFlags(Qt::TextSelectableByMouse);layout->addWidget(details);auto *retryRow=new QHBoxLayout;auto *retryPlay=new QPushButton("Try Play Internally");auto *retryDownload=new QPushButton("Retry Download");retryRow->addWidget(retryPlay);retryRow->addWidget(retryDownload);retryRow->addStretch();layout->addLayout(retryRow);const QString id=item.value("id").toString();connect(retryPlay,&QPushButton::clicked,this,[this,id]{runItemAction(id,"quick_play");});connect(retryDownload,&QPushButton::clicked,this,[this,id]{downloadItem(id);});}activityList_->addWidget(card);
        }activityList_->addStretch();activityStatus_->setText(QString::number(errors)+" errors · "+QString::number(items.size())+" saved items");
    }
    void populateTrackBox(QComboBox *box,const QJsonArray &tracks,int selected,bool subtitles){
        if(!box)return;const QString snapshot=QString::fromUtf8(QJsonDocument(tracks).toJson(QJsonDocument::Compact))+":"+QString::number(selected);if(box->property("trackSnapshot").toString()==snapshot)return;QSignalBlocker blocker(box);box->clear();
        if(tracks.isEmpty()){box->addItem(subtitles?"No subtitles":"No audio tracks",-1);box->setEnabled(false);}
        else{box->addItem(subtitles?"Off":"Disabled",-1);for(const auto &value:tracks){const auto track=value.toObject();const int id=track.value("id").toInt(-1);if(id>=0)box->addItem(track.value("name").toString("Track "+QString::number(id)),id);}int index=box->findData(selected);if(index<0)index=0;box->setCurrentIndex(index);box->setEnabled(true);}
        box->setProperty("trackSnapshot",snapshot);
    }
    QString formatTime(qint64 ms)const{const qint64 total=qMax<qint64>(0,ms/1000);const qint64 h=total/3600,m=(total/60)%60,s=total%60;return h?QString("%1:%2:%3").arg(h).arg(m,2,10,QChar('0')).arg(s,2,10,QChar('0')):QString("%1:%2").arg(total/60,2,10,QChar('0')).arg(s,2,10,QChar('0'));}
    void updatePlayerControls(const QJsonObject &state){
        const bool active=state.value("active").toBool();playerControls_->setEnabled(active);
        const qint64 time=state.value("time_ms").toVariant().toLongLong(),length=state.value("length_ms").toVariant().toLongLong();playerDurationMs_=qMax<qint64>(qint64(0),length);playbackSeek_->setEnabled(length>0);if(!playbackSeek_->isSliderDown()){QSignalBlocker blocker(playbackSeek_);playbackSeek_->setValue(length>0?int(qBound<qint64>(qint64(0),time*1000/length,qint64(1000))):0);}playerTime_->setText(formatTime(time)+" / "+formatTime(length));
        playerMuted_=state.value("muted").toBool();muteButton_->setText(playerMuted_?"Unmute":"Mute");{QSignalBlocker blocker(volumeSlider_);volumeSlider_->setValue(qBound(0,state.value("volume").toInt(100),100));}
        playPauseButton_->setText(state.value("paused").toBool()?"Play":"Pause");const double rate=state.value("rate").toDouble(1.0);for(int i=0;i<speedSetting_->count();++i)if(qAbs(speedSetting_->itemData(i).toDouble()-rate)<0.01){QSignalBlocker blocker(speedSetting_);speedSetting_->setCurrentIndex(i);break;}
        populateTrackBox(audioTrackSetting_,state.value("audio_tracks").toArray(),state.value("audio_track").toInt(-1),false);populateTrackBox(subtitleTrackSetting_,state.value("subtitle_tracks").toArray(),state.value("subtitle_track").toInt(-1),true);
        subtitleDelayLabel_->setText(QString("Subtitle delay: %1 ms").arg(state.value("subtitle_delay_ms").toInt()));recordFilePath_=state.value("recording_path").toString();const bool recording=state.value("recording").toBool();recordButton_->setText(recordFilePath_.isEmpty()?"Record":"Stop Recording");recordStatus_->setText(recording?"Recording: "+QFileInfo(recordFilePath_).fileName():recordFilePath_.isEmpty()?"Ready for in-app recording":"Recording ready to finish: "+QFileInfo(recordFilePath_).fileName());
    }
    void setPlayerVolume(int value){value=qBound(0,value,100);{QSignalBlocker blocker(volumeSlider_);volumeSlider_->setValue(value);}playerControl("volume",{{"volume",value}});}
    void adjustSubtitleDelay(int delta){auto result=playerControl("subtitle_delay",{{"delta_ms",delta}});if(result.contains("subtitle_delay_ms"))subtitleDelayLabel_->setText(QString("Subtitle delay: %1 ms").arg(result.value("subtitle_delay_ms").toInt()));}
    void takePlayerSnapshot(){QString folder=QStandardPaths::writableLocation(QStandardPaths::PicturesLocation)+"/PIXORA";QDir().mkpath(folder);const QString stamp=QDateTime::currentDateTime().toString("yyyyMMdd_HHmmss");QString path=QFileDialog::getSaveFileName(this,"Save video snapshot",QDir(folder).filePath("PIXORA_"+stamp+".png"),"PNG image (*.png)");if(path.isEmpty())return;if(!path.endsWith(".png",Qt::CaseInsensitive))path+=".png";auto result=playerControl("snapshot",{{"path",QDir::toNativeSeparators(path)}});if(!result.contains("error")){recordStatus_->setText("Snapshot saved: "+QFileInfo(path).fileName());recordActivity("Video snapshot saved to "+path);}}
    QJsonObject playerControl(const QString &action,const QJsonObject &fields={}){QJsonObject body=fields;body.insert("action",action);auto result=request("/api/desktop/vlc",body);if(result.isEmpty()||result.contains("error")){const QString message=result.value("error").toString("The internal player could not apply that control.");recordActivity(message,true);if(recordStatus_)recordStatus_->setText(message);return result;}return result;}
    void recordInternalStream(){
        if(!recordFilePath_.isEmpty()){const QString path=recordFilePath_;auto result=playerControl("stop_recording");if(!result.contains("error")){recordFilePath_.clear();recordStatus_->setText("Recording saved: "+QFileInfo(path).fileName());recordActivity("Internal recording saved to "+path);}return;}
        QString folder=downloadFolderSetting_?downloadFolderSetting_->text().trimmed():QString();if(folder.isEmpty())folder=QStandardPaths::writableLocation(QStandardPaths::DownloadLocation)+"/PIXORA";QDir().mkpath(folder);const QString stamp=QDateTime::currentDateTime().toString("yyyyMMdd_HHmmss");QString path=QFileDialog::getSaveFileName(this,"Save internal recording",QDir(folder).filePath("PIXORA_"+stamp+".ts"),"VLC MPEG-TS recording (*.ts)");if(path.isEmpty())return;if(!path.endsWith(".ts",Qt::CaseInsensitive))path+=".ts";auto result=playerControl("start_recording",{{"path",QDir::toNativeSeparators(path)}});if(!result.contains("error")){recordFilePath_=result.value("path").toString(path);recordStatus_->setText("Recording: "+QFileInfo(recordFilePath_).fileName());recordActivity("Internal recording started.");}
    }
    void createFullscreenWindows(){
        if(fullscreenWindow_)return;
        fullscreenWindow_=new QWidget(nullptr,Qt::Window|Qt::FramelessWindowHint);fullscreenWindow_->setAttribute(Qt::WA_DeleteOnClose,false);fullscreenWindow_->setMouseTracking(true);fullscreenWindow_->setStyleSheet(styleSheet()+" QWidget#fullscreenWindow{background:#000000}");fullscreenWindow_->setObjectName("fullscreenWindow");fullscreenLayout_=new QVBoxLayout(fullscreenWindow_);fullscreenLayout_->setContentsMargins(0,0,0,0);fullscreenLayout_->setSpacing(0);
        hideControlsTimer_=new QTimer(this);hideControlsTimer_->setSingleShot(true);connect(hideControlsTimer_,&QTimer::timeout,this,&MainWindow::hideFullscreenControls);
        fullscreenActivityTimer_=new QTimer(this);fullscreenActivityTimer_->setInterval(100);connect(fullscreenActivityTimer_,&QTimer::timeout,this,[this]{if(!fullscreenMode_)return;const QPoint position=QCursor::pos();if(position!=lastFullscreenCursorPos_){lastFullscreenCursorPos_=position;revealFullscreenControls();}});
        auto *escape=new QShortcut(QKeySequence(Qt::Key_Escape),fullscreenWindow_);escape->setContext(Qt::ApplicationShortcut);connect(escape,&QShortcut::activated,this,[this]{if(fullscreenMode_)toggleFullscreen();});
        auto *fkey=new QShortcut(QKeySequence(Qt::Key_F),fullscreenWindow_);fkey->setContext(Qt::ApplicationShortcut);connect(fkey,&QShortcut::activated,this,[this]{toggleFullscreen();});
        auto *space=new QShortcut(QKeySequence(Qt::Key_Space),fullscreenWindow_);space->setContext(Qt::ApplicationShortcut);connect(space,&QShortcut::activated,this,[this]{playerControl("pause");});
        auto *left=new QShortcut(QKeySequence(Qt::Key_Left),fullscreenWindow_);left->setContext(Qt::ApplicationShortcut);connect(left,&QShortcut::activated,this,[this]{playerControl("seek_relative",{{"seconds",-10}});});
        auto *right=new QShortcut(QKeySequence(Qt::Key_Right),fullscreenWindow_);right->setContext(Qt::ApplicationShortcut);connect(right,&QShortcut::activated,this,[this]{playerControl("seek_relative",{{"seconds",10}});});
        auto *up=new QShortcut(QKeySequence(Qt::Key_Up),fullscreenWindow_);up->setContext(Qt::ApplicationShortcut);connect(up,&QShortcut::activated,this,[this]{setPlayerVolume(volumeSlider_->value()+5);});
        auto *down=new QShortcut(QKeySequence(Qt::Key_Down),fullscreenWindow_);down->setContext(Qt::ApplicationShortcut);connect(down,&QShortcut::activated,this,[this]{setPlayerVolume(volumeSlider_->value()-5);});
        auto *mute=new QShortcut(QKeySequence(Qt::Key_M),fullscreenWindow_);mute->setContext(Qt::ApplicationShortcut);connect(mute,&QShortcut::activated,this,[this]{playerControl("mute",{{"muted",!playerMuted_}});});
        auto *nextFrame=new QShortcut(QKeySequence(Qt::Key_N),fullscreenWindow_);nextFrame->setContext(Qt::ApplicationShortcut);connect(nextFrame,&QShortcut::activated,this,[this]{playerControl("next_frame");});
        auto *backLong=new QShortcut(QKeySequence(Qt::SHIFT|Qt::Key_Left),fullscreenWindow_);backLong->setContext(Qt::ApplicationShortcut);connect(backLong,&QShortcut::activated,this,[this]{playerControl("seek_relative",{{"seconds",-30}});});
        auto *forwardLong=new QShortcut(QKeySequence(Qt::SHIFT|Qt::Key_Right),fullscreenWindow_);forwardLong->setContext(Qt::ApplicationShortcut);connect(forwardLong,&QShortcut::activated,this,[this]{playerControl("seek_relative",{{"seconds",30}});});
    }
    void revealFullscreenControls(){
        if(!fullscreenMode_||!playerControls_)return;
        if(cursorHidden_){QApplication::restoreOverrideCursor();cursorHidden_=false;}
        playerControls_->show();fullscreenLayout_->activate();fullscreenWindow_->raise();hideControlsTimer_->start(3000);
    }
    void hideFullscreenControls(){
        if(!fullscreenMode_||!playerControls_)return;
        hideControlsTimer_->stop();playerControls_->hide();fullscreenLayout_->activate();vlcSurface_->setGeometry(fullscreenWindow_->contentsRect());
        if(!cursorHidden_){QApplication::setOverrideCursor(Qt::BlankCursor);cursorHidden_=true;}
    }
    void toggleWindowMaximized(){if(isMaximized()){showNormal();if(maxButton_)maxButton_->setText(QString::fromUtf8("\xE2\x96\xA1"));}else{showMaximized();if(maxButton_)maxButton_->setText(QString::fromUtf8("\xE2\x9D\x90"));}}
    void toggleFullscreen(){
        if(!fullscreenMode_){
            wasMaximizedBeforeFullscreen_=isMaximized();fullscreenReturnPage_=pages_->currentIndex();pages_->setCurrentIndex(5);createFullscreenWindows();
            QScreen *screen=QGuiApplication::screenAt(QCursor::pos());if(!screen)screen=QGuiApplication::primaryScreen();fullscreenWindow_->winId();if(screen&&fullscreenWindow_->windowHandle())fullscreenWindow_->windowHandle()->setScreen(screen);
            playerOptions_->hide();playerSubtitleTools_->hide();recordStatus_->hide();playerControlsLayout_->setContentsMargins(12,7,12,7);playerControlsLayout_->setSpacing(5);
            playerLayout_->removeWidget(vlcSurface_);vlcSurface_->setParent(fullscreenWindow_);vlcSurface_->setMinimumSize(0,0);vlcSurface_->setStyleSheet("background:#000000;border-radius:0px");vlcSurface_->setMouseTracking(true);fullscreenLayout_->addWidget(vlcSurface_,1);vlcSurface_->show();
            playerLayout_->removeWidget(playerControls_);playerControls_->setParent(fullscreenWindow_);playerControls_->setStyleSheet("QFrame#card{background:rgba(17,18,26,238);border:1px solid rgba(180,150,255,95);border-radius:14px}");playerControls_->setMouseTracking(true);for(auto *child:playerControls_->findChildren<QWidget*>())child->setMouseTracking(true);fullscreenLayout_->addWidget(playerControls_);playerControls_->show();
            fullscreenMode_=true;lastFullscreenCursorPos_=QCursor::pos();fullscreenButton_->setText("Exit Full Screen");hide();fullscreenWindow_->showFullScreen();fullscreenWindow_->raise();fullscreenWindow_->activateWindow();if(fullscreenActivityTimer_)fullscreenActivityTimer_->start();
            QCoreApplication::processEvents(QEventLoop::AllEvents,40);fullscreenLayout_->activate();vlcSurface_->setGeometry(fullscreenWindow_->contentsRect());
            const auto bound=request("/api/desktop/vlc",{{"action","bind"},{"window_handle",QString::number(quintptr(vlcSurface_->winId()),16)}});vlcBound_=bound.value("ok").toBool();
            revealFullscreenControls();
        }else{
            fullscreenMode_=false;if(hideControlsTimer_)hideControlsTimer_->stop();if(fullscreenActivityTimer_)fullscreenActivityTimer_->stop();if(cursorHidden_){QApplication::restoreOverrideCursor();cursorHidden_=false;}
            fullscreenLayout_->removeWidget(playerControls_);playerControls_->setParent(playerPage_);playerControls_->setStyleSheet(QString());playerControlsLayout_->setContentsMargins(16,13,16,13);playerControlsLayout_->setSpacing(10);playerOptions_->show();playerSubtitleTools_->show();recordStatus_->show();playerLayout_->addWidget(playerControls_);playerControls_->show();
            fullscreenLayout_->removeWidget(vlcSurface_);vlcSurface_->setParent(playerPage_);vlcSurface_->setMinimumSize(0,300);vlcSurface_->setStyleSheet("background:#050509;border-radius:14px");playerLayout_->insertWidget(2,vlcSurface_,1);playerLayout_->activate();vlcSurface_->show();
            fullscreenWindow_->hide();fullscreenButton_->setText("Full Screen");pages_->setCurrentIndex(qBound(0,fullscreenReturnPage_,pages_->count()-1));if(wasMaximizedBeforeFullscreen_)showMaximized();else showNormal();show();raise();activateWindow();
            QCoreApplication::processEvents(QEventLoop::AllEvents,40);
            const auto bound=request("/api/desktop/vlc",{{"action","bind"},{"window_handle",QString::number(quintptr(vlcSurface_->winId()),16)}});vlcBound_=bound.value("ok").toBool();
        }
    }
    bool eventFilter(QObject *watched,QEvent *event) override{
        QWidget *watchedWidget=qobject_cast<QWidget*>(watched);
        if(watchedWidget==vlcSurface_&&event->type()==QEvent::MouseButtonDblClick){toggleFullscreen();return true;}
        if(!fullscreenMode_&&!isMaximized()&&event->type()==QEvent::MouseButtonPress){auto *mouse=static_cast<QMouseEvent*>(event);if(mouse->button()==Qt::LeftButton){const QPoint p=mouse->globalPosition().toPoint();const QRect r=frameGeometry();const int edge=6;Qt::Edges edges;if(p.x()<=r.left()+edge)edges|=Qt::LeftEdge;else if(p.x()>=r.right()-edge)edges|=Qt::RightEdge;if(p.y()<=r.top()+edge)edges|=Qt::TopEdge;else if(p.y()>=r.bottom()-edge)edges|=Qt::BottomEdge;if(edges&&windowHandle()&&windowHandle()->startSystemResize(edges))return true;}}
        const bool onTitleBar=titleBar_&&watchedWidget&&(watchedWidget==titleBar_||titleBar_->isAncestorOf(watchedWidget))&&!qobject_cast<QPushButton*>(watchedWidget);
        if(onTitleBar&&!fullscreenMode_){
            if(event->type()==QEvent::MouseButtonDblClick){toggleWindowMaximized();return true;}
            if(event->type()==QEvent::MouseButtonPress){auto *mouse=static_cast<QMouseEvent*>(event);if(mouse->button()==Qt::LeftButton&&!isMaximized()){draggingWindow_=true;dragOffset_=mouse->globalPosition().toPoint()-frameGeometry().topLeft();return true;}}
            if(event->type()==QEvent::MouseMove&&draggingWindow_){auto *mouse=static_cast<QMouseEvent*>(event);if(mouse->buttons()&Qt::LeftButton){move(mouse->globalPosition().toPoint()-dragOffset_);return true;}}
            if(event->type()==QEvent::MouseButtonRelease&&draggingWindow_){draggingWindow_=false;return true;}
        }else if(event->type()==QEvent::MouseButtonRelease)draggingWindow_=false;
        if(fullscreenMode_){
            if(watched==fullscreenWindow_&&event->type()==QEvent::Close){toggleFullscreen();return true;}
            switch(event->type()){
                case QEvent::MouseMove:case QEvent::MouseButtonPress:case QEvent::MouseButtonRelease:case QEvent::Wheel:case QEvent::KeyPress:
                    revealFullscreenControls();break;
                default:break;
            }
        }
        return QMainWindow::eventFilter(watched,event);
    }
    void navigate(int i){if(i==pages_->currentIndex())return;auto *old=pages_->currentWidget();auto *eff=new QGraphicsOpacityEffect(old);old->setGraphicsEffect(eff);auto *anim=new QPropertyAnimation(eff,"opacity",this);anim->setDuration(110);anim->setStartValue(1.0);anim->setEndValue(0.25);connect(anim,&QPropertyAnimation::finished,this,[this,i]{pages_->setCurrentIndex(i);auto *p=pages_->currentWidget();auto *e=new QGraphicsOpacityEffect(p);p->setGraphicsEffect(e);auto *a=new QPropertyAnimation(e,"opacity",this);a->setDuration(260);a->setStartValue(0.25);a->setEndValue(1.0);a->setEasingCurve(QEasingCurve::OutCubic);connect(a,&QPropertyAnimation::finished,e,&QObject::deleteLater);a->start(QAbstractAnimation::DeleteWhenStopped);});anim->start(QAbstractAnimation::DeleteWhenStopped);for(int n=0;n<nav_.size();++n){nav_[n]->setProperty("active",n==i);nav_[n]->style()->unpolish(nav_[n]);nav_[n]->style()->polish(nav_[n]);}}
    void fadeIn(){auto *e=new QGraphicsOpacityEffect(centralWidget());centralWidget()->setGraphicsEffect(e);auto *a=new QPropertyAnimation(e,"opacity",this);a->setDuration(420);a->setStartValue(0.0);a->setEndValue(1.0);a->setEasingCurve(QEasingCurve::OutCubic);connect(a,&QPropertyAnimation::finished,e,&QObject::deleteLater);a->start(QAbstractAnimation::DeleteWhenStopped);}
    QJsonObject exchange(int p,const QString &route,const QJsonObject &body={},bool authenticate=false,int timeout=500){
        QNetworkRequest req(QUrl(QString("http://127.0.0.1:%1%2").arg(p).arg(route)));req.setHeader(QNetworkRequest::ContentTypeHeader,"application/json");
        if(authenticate)req.setRawHeader("X-Engine-Token",engineToken_.toUtf8());
        auto *r=body.isEmpty()?backend_->get(req):backend_->post(req,QJsonDocument(body).toJson());QEventLoop loop;QTimer timer;timer.setSingleShot(true);connect(r,&QNetworkReply::finished,&loop,&QEventLoop::quit);connect(&timer,&QTimer::timeout,&loop,&QEventLoop::quit);timer.start(timeout);loop.exec();
        if(!r->isFinished()){r->abort();r->deleteLater();return {};}
        const int code=r->attribute(QNetworkRequest::HttpStatusCodeAttribute).toInt();const QByteArray payload=r->readAll();auto o=QJsonDocument::fromJson(payload).object();if(o.isEmpty()&&code>=400)o.insert("error",QString("Request failed (HTTP %1)").arg(code));r->deleteLater();return o;
    }
    void ensureBackend(){
        if(authenticated_&&port_>0&&engineProcess_->state()!=QProcess::NotRunning)return;
        if(engineProcess_->state()==QProcess::NotRunning){
            const QString localData=qEnvironmentVariable("LOCALAPPDATA",QStandardPaths::writableLocation(QStandardPaths::GenericDataLocation));
            QString root=localData+"/PIXORAData/Runtime";QString path=root+"/PIXORARuntime.exe";
            if(!QFileInfo::exists(path)){root=localData+"/LinkToVLCData/Runtime";path=root+"/LinkToVLCRuntime.exe";}
            if(!QFileInfo::exists(path)){status_->setText("PIXORA runtime is missing. Reinstall the app.");return;}
            engineToken_=QUuid::createUuid().toString(QUuid::WithoutBraces).remove('-')+QUuid::createUuid().toString(QUuid::WithoutBraces).remove('-');
            QProcessEnvironment env=QProcessEnvironment::systemEnvironment();env.insert("PIXORA_ENGINE_TOKEN",engineToken_);
            engineProcess_->setProcessEnvironment(env);engineProcess_->setWorkingDirectory(root);engineProcess_->setProgram(path);engineProcess_->setArguments({"--backend-only"});engineProcess_->start();
            if(!engineProcess_->waitForStarted(2500)){status_->setText("Could not start the PIXORA runtime.");return;}
        }
        for(int attempt=0;attempt<24&&engineProcess_->state()!=QProcess::NotRunning;++attempt){
            for(int p=8765;p<=8785;++p){QTcpSocket probe;probe.connectToHost(QHostAddress::LocalHost,quint16(p));if(!probe.waitForConnected(12))continue;probe.disconnectFromHost();
                const auto ping=exchange(p,"/api/ping",{},false,160);const qint64 serverPid=ping.value("pid").toVariant().toLongLong();if(ping.value("app").toString()!="PIXORA"||serverPid<=0)continue;
                const QString challenge=QUuid::createUuid().toString(QUuid::WithoutBraces).remove('-');const auto hello=exchange(p,"/api/desktop/handshake",QJsonObject{{"challenge",challenge}},true,300);
                // PyInstaller one-file launches a child process for the HTTP server, so its PID can differ from QProcess::processId().
                // The inherited random token and HMAC challenge prove this is the runtime started above.
                const QByteArray expected=QMessageAuthenticationCode::hash((challenge+":"+QString::number(serverPid)).toUtf8(),engineToken_.toUtf8(),QCryptographicHash::Sha256).toHex();
                if(hello.value("ok").toBool()&&hello.value("pid").toVariant().toLongLong()==serverPid&&hello.value("proof").toString().toLatin1()==expected){port_=p;authenticated_=true;return;}
            }
            QCoreApplication::processEvents(QEventLoop::AllEvents,15);QThread::msleep(25);
        }
        authenticated_=false;port_=0;
    }
    QJsonObject request(const QString &route,const QJsonObject &body={}){
        ensureBackend();if(!authenticated_||port_<=0)return {{"error","Could not authenticate the PIXORA runtime."}};
        auto result=exchange(port_,route,body,true,1800);if(result.isEmpty()){authenticated_=false;port_=0;}return result;
    }
    void stopBackend(){
        if(!engineProcess_)return;
        if(authenticated_&&port_>0){exchange(port_,"/api/desktop/vlc",QJsonObject{{"action","stop"}},true,1000);exchange(port_,"/api/desktop/shutdown",QJsonObject{{"close",true}},true,600);}
        if(engineProcess_->state()!=QProcess::NotRunning&&!engineProcess_->waitForFinished(2500)){engineProcess_->terminate();if(!engineProcess_->waitForFinished(1000)){engineProcess_->kill();engineProcess_->waitForFinished(1000);}}
        authenticated_=false;port_=0;
    }
    void startConversion(){
        if(convertInput_->text().isEmpty()||!QFileInfo::exists(convertInput_->text())){convertStatus_->setText("Choose an existing video or audio file first.");recordActivity("Choose an existing video or audio file before converting.",true);return;}
        QJsonObject d{{"input",convertInput_->text()},{"format",convertFormat_->currentData().toString()},
            {"quality",convertQuality_->currentData().toString()},{"resolution",convertResolution_->currentData().toString()},
            {"bitrate",convertBitrate_->currentData().toString()},{"output_dir",convertOutputDir_->text()},
            {"output_name",convertName_->text()},{"metadata",convertMetadata_->isChecked()},
            {"normalize",convertNormalize_->isChecked()}};
        auto o=request("/api/convert/start",d);if(o.contains("error")){convertStatus_->setText(o.value("error").toString());recordActivity(o.value("error").toString(),true);return;}
        convertId_=o.value("id").toString();convertOutputFile_=o.value("output").toString();convertProgress_->setValue(0);convertOpen_->setEnabled(false);pollConversion();
    }
    void pollConversion(){
        auto o=request("/api/convert/status");if(o.isEmpty())return;
        const QString state=o.value("status").toString();const QString msg=o.value("message").toString();
        if(!msg.isEmpty())convertStatus_->setText(msg);
        convertProgress_->setValue(o.value("progress").toInt());convertOutputFile_=o.value("output").toString();
        const bool active=state=="queued"||state=="preparing"||state=="converting";
        convertStart_->setEnabled(!active);convertCancel_->setEnabled(active);
        convertOpen_->setEnabled(state=="complete"&&!convertOutputFile_.isEmpty());
        if(state=="error"&&!o.value("error").toString().isEmpty()){convertStatus_->setText(o.value("error").toString());convertStatus_->setToolTip(o.value("error").toString());}
        if(state=="cancelled")convertProgress_->setValue(0);
    }
    void refresh(){
        auto o=request("/api/desktop/state");
        if(o.isEmpty()||o.contains("error")){status_->setText(o.value("error").toString("Connecting to PIXORA..."));return;}
        port_=o.value("port").toInt(port_);
        if(!themeLoaded_){accentColor_=o.value("accent").toString("#7c5cff");applyTheme(o.value("theme").toString("dark")!="light");themeLoaded_=true;}
        loadSettings(o);if(pairingPin_)pairingPin_->setText("Connection PIN: "+o.value("pin").toString("unavailable")+(o.value("remote_access").toBool()?" · remote access enabled":" · remote access disabled"));
        const auto items=o.value("items").toArray();renderLibrary(items);renderActivity(items,o.value("conversion").toObject());int errorCount=0;for(const auto &value:items)if(!value.toObject().value("error").toString().isEmpty())++errorCount;
        status_->setText("Ready | "+QString::number(items.size())+" items | "+QString::number(errorCount)+" issues");status_->setToolTip("Open Activity to review playback and download details.");
        const bool active=o.value("vlc_active").toBool();if(active)playerTitle_->setText(o.value("vlc_title").toString("Playing"));updatePlayerControls(o.value("vlc_playback").toObject());if(active&&!wasVlcActive_&&pages_->currentIndex()==0)navigate(5);wasVlcActive_=active;
        if(!vlcBound_&&vlcSurface_){const auto bound=request("/api/desktop/vlc",{{"action","bind"},{"window_handle",QString::number(quintptr(vlcSurface_->winId()),16)}});vlcBound_=bound.value("ok").toBool();}
        pollConversion();
    }
    void post(const QString &action,bool selectedStream=false,const QString &downloadFormat=QString()){
        Q_UNUSED(selectedStream);
        const QString page=url_?url_->text().trimmed():QString();
        if(page.isEmpty()){status_->setText("Paste a video or page link first");recordActivity("Paste a video or page link first.",true);return;}
        QJsonObject data{{"page",page},{"title",page},{"action",action}};
        if(action=="download")data.insert("download_format",downloadFormat);
        if(action=="quick_play"||action=="vlc_play")data.insert("window_handle",QString::number(quintptr(vlcSurface_->winId()),16));
        const auto result=request("/api/add",data);
        if(result.isEmpty()||result.contains("error")){const QString message=result.value("error").toString("Could not reach the local service");status_->setText("Couldn't add link · see Activity");recordActivity(message,true);return;}
        if(action=="none"){
            const auto links=result.value("share_links").toArray();QStringList options;
            for(const auto &value:links){const auto endpoint=value.toObject();options.append(endpoint.value("name").toString()+" ("+QUrl(endpoint.value("url").toString()).host()+")");}
            if(options.isEmpty()){status_->setText("No sharing address is available");return;}
            bool ok=true;QString choice=options.first();
            if(options.size()>1)choice=QInputDialog::getItem(this,"Share video","Choose a network",options,0,false,&ok);
            if(!ok)return;
            const int index=options.indexOf(choice);const auto endpoint=links.at(qMax(0,index)).toObject();
            QApplication::clipboard()->setText(endpoint.value("url").toString());status_->setText(endpoint.value("name").toString()+" share link copied");return;
        }
        status_->setText(action=="quick_play"?"Opening the internal player...":action=="vlc_play"?"Opening VLC...":"Sent to PIXORA");if(action=="quick_play")navigate(5);
    }
    QList<QPushButton*> nav_;QStackedWidget *pages_{};ParticleBackground *backdrop_{};QNetworkAccessManager *backend_{};QTimer *poll_{},*hideControlsTimer_{},*fullscreenActivityTimer_{};QLineEdit *url_{},*convertInput_{},*convertOutputDir_{},*convertName_{},*downloadFolderSetting_{},*vlcPathSetting_{},*cookiesFileSetting_{},*subtitleLanguagesSetting_{};QComboBox *convertFormat_{},*convertQuality_{},*convertResolution_{},*convertBitrate_{},*qualitySetting_{},*themeSetting_{},*accentSetting_{},*browserCookiesSetting_{},*defaultDownloadFormatSetting_{},*speedSetting_{},*audioTrackSetting_{},*subtitleTrackSetting_{},*aspectRatioSetting_{};QCheckBox *convertMetadata_{},*convertNormalize_{},*remoteAccessSetting_{},*downloadSubtitlesSetting_{},*saveThumbnailSetting_{};QSlider *playbackSeek_{},*volumeSlider_{};QProgressBar *convertProgress_{};QPushButton *convertStart_{},*convertCancel_{},*convertOpen_{},*playPauseButton_{},*fullscreenButton_{},*recordButton_{},*muteButton_{},*snapshotButton_{},*maxButton_{};QLabel *convertStatus_{},*tailscaleStatus_{},*playerTitle_{},*playerTime_{},*subtitleDelayLabel_{},*recordStatus_{},*status_{},*settingsStatus_{},*activityStatus_{},*pairingPin_{};QString convertId_,convertOutputFile_,recordFilePath_,pluginPath_,tailscaleAddress_,engineToken_,accentColor_="#7c5cff",librarySnapshot_,activitySnapshot_;QStringList activityMessages_;QVBoxLayout *list_{},*activityList_{},*playerLayout_{},*playerControlsLayout_{},*fullscreenLayout_{};QWidget *vlcSurface_{},*sidePanel_{},*playerHeader_{},*playerPage_{},*playerControls_{},*playerOptions_{},*playerSubtitleTools_{},*fullscreenWindow_{};QFrame *titleBar_{};QPoint dragOffset_,lastFullscreenCursorPos_;QLabel *playerHint_{};QProcess *engineProcess_{};qint64 playerDurationMs_=0;int fullscreenReturnPage_=0,port_=0;bool darkTheme_=true,themeLoaded_=false,settingsLoaded_=false,vlcBound_=false,wasVlcActive_=false,playerMuted_=false,authenticated_=false,cursorHidden_=false,fullscreenMode_=false,draggingWindow_=false,wasMaximizedBeforeFullscreen_=false;
};
int main(int argc,char **argv){QApplication app(argc,argv);app.setApplicationName("PIXORA");MainWindow w;w.show();return app.exec();}
#include "main.moc"


