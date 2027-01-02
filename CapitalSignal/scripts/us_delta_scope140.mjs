// US-only supplementary cache cohort. Frozen equals baseline for these paths.
// Rank by signed compressed size delta descending, then by CIK ascending.
import {calculate as prior,visible,bridge,availability,alignment,annualPath} from "./us_cash_scope136.mjs";
import {catalog} from "./us_cash_strip_scope121.mjs";
export {visible,bridge,availability,alignment,annualPath};
const revision="88563eaea3e3989b64448fa1fc94ab9dbcfaca0c",version="cs227.us.delta.140.1",vintage="2026-12-23";
const scope={"start":321,"end":384,"denominator":862,"baseline":"b5457adbec3a48f4549bc3f2c39a6ebd20a67135","current":"d3045f58fb8f51751f544a5e166103bcbab8e00c","frozen":"fc12aa5c610192395cdedbc364d8cda94f6427a1","projection":"901e669be19f11fae4cf697639ca95f5a80cb7d5","current_denominator":2734,"prior_denominator":1872,"byte_deltas":[-1,-1,-1,-1,-1,-1,-1,-1,-1,-1,-1,-1,-1,-1,-1,-1,-1,-1,-1,-1,-1,-1,-1,-1,-1,-1,-1,-1,-1,-1,-1,-1,-1,-1,-1,-1,-1,-1,-1,-1,-1,-1,-1,-1,-1,-1,-1,-1,-1,-1,-1,-1,-1,-1,-1,-1,-1,-1,-1,-1,-1,-1,-1,-1]};
const files=[
  "0001384905-ad0c92c1bb994557459621143c56750bea946ca90e53164b0d92a81c4e19304e.json",
  "0001385157-a5de0e8f6e78b5a8cc599e8a72f347ae7126d90464302b535224e151d0ee3eef.json",
  "0001389050-c99bc02672de461ae05d2656b0ba8868051b8d7dc93f668d0785a08653b02ba0.json",
  "0001393818-42ba602a68094f1badd8e8b1dfbbd3bfefac5d510b701a8bb8dbca178c5418e6.json",
  "0001395942-830b904b2522aedda6273df86436ee79fafab638fdb2f2637cbafc840cd4f726.json",
  "0001396009-922291e7ec17cccf09c7420d328c1d527349b5fb1f459f387db85ab8b63011c1.json",
  "0001397187-1113951c8888ff2805b8ecb620c935c637ddc0b7b3124c6d0279cebb30ef5378.json",
  "0001402057-38b539afbc4ebfdea6c53862a04bf950f6929cbafdad23b199ca54ecd02e6794.json",
  "0001404912-06aff7f0394173523b3546f53e144b4b3dccc74184236dc4cc2572d3c8aedb69.json",
  "0001408075-edfd1838e4f999c9fddd1656e3f75e22509a35f3e41451431b71e1978dfbf48b.json",
  "0001408198-5e69e839985827f2642d5bb30b4d7d177e4cc3e9a115084a726125b47b7d55ad.json",
  "0001413329-4e7b7a242d84e5fbb5e2522c39f12f82c9f800203cd57b841de4f0cd735d4682.json",
  "0001415404-2d051573b0d916ba9338c64911171b2f93d1e171e8a6daf82e2e46699f113e49.json",
  "0001433270-e5ae7fd11c0cee70aead526b2f6cc9ba1d2f0873cf21880cdb041b2ca09c3d05.json",
  "0001438133-a3c2c6f54e1df4c14765d4feb54e96b917f405cbd0d3f90fa689cce11a10ad71.json",
  "0001447669-2bd72db47294fa8e9d3ce4e878494186f503d1905151a81ea354ed11f86685db.json",
  "0001463101-0c77ea87d445b4e2a3c9314a397dfb2fcd462b0940ad40daffccb64c001d2f73.json",
  "0001474735-b2c0c730104e854c8c29aeddfeb0222eab3fc23f86bbda2197f7efb567fb056a.json",
  "0001475922-863ef36b0dbe61cd8fa1056309f6ecc7bbc3a15ea86b30fd1f7637d6a179c120.json",
  "0001479094-8a6774a44e7ce757c5d70eedf521343fcda3ece875673e06704f51d9619e198c.json",
  "0001482981-dbdb6084af3f51067535fe236438f86dc661eb7702ee0ed22c71854480ab89bf.json",
  "0001483994-93aa7882597f996db340533e301c28ccc3b099a78715555eecc3e39213aa46a0.json",
  "0001493594-961f5185c1f0fed64b6663d074f0d1742bc8a48d6231bded9500a66dcccc7503.json",
  "0001494259-c2bffe65143570c4be60db0736b24beb73f0c4ce733c75479a2638835d8eca94.json",
  "0001495932-435c4d7f1cd276bee5612a67643d7fb82a5bb2af39794dbb9e88f4ec08699569.json",
  "0001507079-f35b610cbd3957fa3fb701bed4b0c4db3125c1535d3bc6b93e0628f007dd5a0c.json",
  "0001513761-ff7c052b091156d849c9c1eb657db5a1545e25e9be754d848b34fe802567915a.json",
  "0001513845-88801671b6f1d6e618c2790afffc10ecf5caf4bb7388f4ad7e1685014882d8b1.json",
  "0001521036-a1f2d549792ffc90bdd9875525e4743b063a30612dacfe6a04dcf90fe854cd95.json",
  "0001526113-d534455a6ff5d885bfa5a474da6e080a8c2a80b557cba210ef37985e7f47731c.json",
  "0001531152-5a872713fffd4e5a0be3b946bb227bd70a6f54a8342afbd8ec1db51e45e4a97a.json",
  "0001539838-43f7818caf13f9d569f977e0703859ff7c88e63c7cacba2949363b7dac659495.json",
  "0001556593-841fd329b3404e414b6edc454afee3dbc2539f11c903ada267ebc94dc0e4210f.json",
  "0001559720-ceb9e1993a76faf95e63c46f3e852f46ba0b09577c151f69208e4c30ccb25858.json",
  "0001562401-e774ae6d70f37258ed03e22691130eef7f76a935305fb0b30f7525a94a131766.json",
  "0001571123-e9e24c9fe82a2132aa521665aa6a8e069615ff7451062d1c11f08ab39e989669.json",
  "0001579298-e9d40466bdbd202568c99d19e68390c7a70f69def80f741f421fac775429b7b9.json",
  "0001580808-06c0750ce178eb380650ee3fc93b5f1d005b8d75d03e48f2f63dd1c1c6756a2f.json",
  "0001590717-f1301558e7d15ee4211f7267e482116eec94e5511b3313149ac61694471f26b5.json",
  "0001596967-561de6cbb23754af19ed12893fcb243ae8fdf87692b64403cbcd00f965017881.json",
  "0001599617-90bb024c396914d0388148699e1b251595cc199a2ad218203b9088ec8170d324.json",
  "0001601046-0ac31a7f6a39612ef801ceb6e68faa238a850065a34fa66ec0c6250e92f1c875.json",
  "0001610520-c7628a2971aa16702080bc570fcbb556dc5a0b7f3baeb19af481610c603eddb1.json",
  "0001616000-ab9bfaeaeaeb1f581f9a7f69874de1c7bf61c8e55e1987e5e95d77d1842a4ba3.json",
  "0001616533-d35dca83da98b5200fea9cf0250a4cd99c7fb5f946ea4836121851420cfceb10.json",
  "0001616862-f86e4d94cc3b6fc997f621e6beb6255cd36551a882a32bc0890119ae22b2cdb8.json",
  "0001623925-1e5ee0d716165868f46b339deb744ef085e3b0e0dc0af84775dd3abc4242f5e0.json",
  "0001628369-7c897fce04b55df2d7ce8f60e886ad43ae0e84c8ad55fcae7aca6afab8d6abdb.json",
  "0001629019-26a7b976a97c6ad37416b9fa9e2411e050d028a9f5c4681361861fa8a572a095.json",
  "0001633978-88a3dfdb4c4d4d973adf23dcc58afb55cd98e7dfff29c63c310ef9a68802c608.json",
  "0001635088-ee6499ea29edde9e9ec54029975085286920bb006fbd4cabd0bd5a67fbef0453.json",
  "0001636222-d358915885192d11f73add8588efe2a0651825cb5b26a22c1375cfe754af2c2a.json",
  "0001646972-7bb18e38746f00d6bed7852273ed4253a0c462f1abb6c7354bb6a1191dfaefea.json",
  "0001647088-4fbf605711342599447fd43ffbde49cc14860dc8860fb0bb81dc075058ff806b.json",
  "0001651308-e26699c17b3db793a2b976aaf6bbb7c8e4142cc834f1bb2ccf1276579412c84c.json",
  "0001652044-9dd629aeaaf7089124dc62ecdc753d3b6715d8f75ff3de021889ff2e907b19e3.json",
  "0001658566-57526bfcc54b1a155839dc3bb839bc5c145b1c7ff1a19b97c7dd209d7c5dd3bb.json",
  "0001659166-d4d2f5e829c75eef05ec31923747952cd7c55fcfb0a4f779fa9e252817fd92ab.json",
  "0001665918-d20c1b2122ccd69b00694c32c59795454035952952f5799cab8e9a1505ad1354.json",
  "0001666134-961968a405fcbb8154392d5d9572b957514ca1d9ab278d6c81af83e3dac23fe9.json",
  "0001666700-e9705e8f9c42f1ce111ab7dc36d695688573608b6ea9709c516a211375573281.json",
  "0001668397-77cdf2840116f25f4e9d4b026d5a870d1cb6a731f481e23acafa3e0839040405.json",
  "0001669811-ecf02500ac5efa67ad9f305bb57b16427923a745674800ed84ae3be507bf8ddf.json",
  "0001671933-eca6f9b4918afdb6867c0030e656c5d91d8bc48b143dd25622e025f1a3a984bc.json"
];
const facts=[
  ["0001384905","2de4ebe5eabb6a7ba27fd9424d013e2104a08a94","fc9573f8e5ff408ecc36f559ad6c760ba5c167e1ad62b0008e036c32f88e4bd7","9a6ba4a89b4550864a4d92fb8a57d073a1cd163ee7a682e3ac25d97ae7225b6d",321,"92800724a7cfcc6af8e92f4d49071613fc829bda"],
  ["0001385157","e8b1023ada8fe47642576384c8b99871f5a48742","7330547f5a4d12c4382927c1be633f33e6fee4ecd4bffd1d965f67a28c5dd9d8","525165c1e701ba2429f7c5ed4f34e8ae80468786ab533a3080766ce0538e5618",322,"de08adab12efc713aa9455f43f613a963b41a31e"],
  ["0001389050","9d585faf168427cc275a8292a66dc1a5b43f4969","f31be4937143eb655d3e0f0f878b0a9d65941c33a7fda04d6d158b3557d4891f","6f1431afa47e13651cf80c9923c97da4aa2173f639625efb95d865e57a690365",323,"b7a1679e40fd2a5c851fd65339830b9ae7cc5573"],
  ["0001393818","5e94c0283a2726025a7c6cbb1ff8da480cc30b3a","36cd7f14ba4639cf24e2fc0e0080b3134ef2bbdbabc9bfe3b04bab0643e292d2","7dee4b6f4369cdf40d4afa4014ec6e0bf8a61c8747621bca07e25847a493c5c2",324,"e87d6744785c9312934ab10495f36b8b7d733751"],
  ["0001395942","5339e0a54007656f01c17a098bc94964464beca6","15306664a4d1c883103a6e77e08876a9660411b8d8bd4120ba56aac533f9c2fd","93ff5db0d05a924993ec37ae4111b0b992a797d1de4604da2b70db356a2659e6",325,"f08184a6962a669c5363c9eae26dee5bce24ad31"],
  ["0001396009","ed88730ec7a68156e799b376052d1a31fa1db771","f766de8d754b163ab85918cc30b237a81f7ebce860062b181bc9dda024109169","a8a38de757e74a7cb64e02c93a549ecb1f94ca31b94f4313b9b5c7bfe05227c1",326,"d9274c7a177494fc7ed1ac852a4e9fadf76171c5"],
  ["0001397187","fc0da6f5800378912dddd628414caa092dbbbe3f","5e9eadbc1cea8b14ddae9de8971799bea52284556cdc5b88684d794cca33ddb6","3ea946d8b094cf6e170cac299297c23c8f0c2e838803961ce7237556312a9d38",327,"acb16dd36bc0282ece17436fda8677ccc1bf6878"],
  ["0001402057","273ff24ba37afee1821e42ebf7df6fedceb1681c","2d1573752006c829780dd32df38f64dfa3f1a352abeaf5580e1f7f565c139c10","57503c8d2d832edf71d0f8e02118a304cdb6e066b79d10310789f56f0ba34aae",328,"63093def79cb8146c3c1b49d041c50cec4ed4996"],
  ["0001404912","a35727a9bfceb74037525f0396219d9da6fb4314","9756b651a9ecb9190bf6283eb29f8b4f7b04cfefa8f619391578d194ad6b6a0b","e9c3fd1daa3a21ea47e2da13efe2d4dfdfc397ac15d8f97e4224a1b71ca783c5",329,"ea48cf492d2c78a4dd0f2c3af82ba046d1691512"],
  ["0001408075","756aa6364ded8d7e038970809f03f1e4d72c5253","02c83625abe8f6178e02c00474b45fc79958a492add3f8754fab0ddebadba29a","9cdd37e89cff32272d8f8168e971de742828017c8ca16197eff5e042f61d9b41",330,"52639d369d15cf4ebe1a806b9a72dd59f040315d"],
  ["0001408198","22bb9bbf6acda2b8e4af7c889fb5a76ab6b6c177","e4b879df26147355e8e7e792a8b1bff414baaaa914f116198e175143da5e5b38","fbecfef583ecac4b2f1d3d0192b5b0c2d69611df66ef63f3f1772b3b175c24d2",331,"89a5bd7843b2b70ea7b0ad181be20f1808446418"],
  ["0001413329","103a13e99f911880dfd8270dc6023bcfeaea1618","383defddf3f938f46eb2152b3e4338ac687e3608be785ddd4b75f7ea85fb61b6","99f1725286e696fa73db4aacbd885e1b1dcc93cb5ba960dc3e4500c43eb53ff7",332,"8f59d7dd63c973b0f3cab7f053b383256f87d431"],
  ["0001415404","f5773a90f7406a883675e17fcd8931c9ce661a76","27cb2416301b2d2df2f030847e4a9d05c0fed4a45fe3b0a4c73918650cdcb15f","b4ea56fe17efbb94a7e80d4ec79bcf38e66584c07d2c58001f957374a66df2ee",333,"908e294abe8225db3725563a9366140db62fb023"],
  ["0001433270","bf29062a18662a94dcf840c9ea95bc9c13b7bb03","598c94a787c61f046eaca55f387b4d4cc9462909f9edae9360b4b843f122f4c0","2833770251bd3820ac1b1a21a18a746a82645f55e4cd5cb365fb6ae7af6ad65c",334,"d51141a70d9a540bc6d089e3b1490d1d47a04741"],
  ["0001438133","9bc0c449c5deffb03901e469cc32f2b07344ce69","e73c30688333ffe2715ce389617c21cf9876d5ea3635076091f9a76d6efed91f","fb9f7d2076e77669f9eab8f490714d994a50f412371242919354b185c71d096f",335,"4541377eccf494b874093f86d2b91050cd977ea1"],
  ["0001447669","27b4c1db940e0ea6f2f03ebc9954c01e24972b2b","c193d56c1f55604c3882f46edec3572e98b9c0fbeb06d7595f62181ac4cf228c","dd9b719edb8b2f1e7e4942d89b4076bb8767e44ba2b625e56d7de7e30ac0364e",336,"5de8c5d40d5e08220e544a8a288b99f0113314d4"],
  ["0001463101","a41589fc98974e8e2f76e1dd95135b9854741fea","be68e2eff08128bf6e13de6fd82b36c5ff76b743c6da9e715e413c0ef184dbe9","33e240061ecfa2081e51e7e27ad36aaf85877c4e79c8698806eb06f60e6cbaf9",337,"3fa9f31d95c60ff3b30c64e2c4194454f85ef1ff"],
  ["0001474735","7a563c132e79a699b4284850e562142b9c2e9163","352437181330686dc66c0d5aa7487b6524bf868a324adec6d3ca168d4ab69e35","eeffad643c46da4eda45ffb86621676a9b2836ae29cdc955eea60df0fe2d0baa",338,"7ab829eb08eb230f78417dcf3d1e1a1c2e3fc17a"],
  ["0001475922","9877778df26a244347c1ed281011c3865557968a","9551b881457c43c22f9d2881bd112c834ae58684782219df928f1b051301d166","4bea90f6c1578fc39e26d1a49adb890ca2c10ab37428d3ec82b93fcad1f0fde0",339,"375a7f0b17d6658ace4b6d8ae48ad2890ae93459"],
  ["0001479094","69b02bc3c572b1f7241d13f2c0cab14812f699fe","06f1a2b34a022a9624e81f2306c286d8078691e891047fcbcf76d8e71536d184","28d39054fb97d9800fc859dbbb2c222d049cb91db83d37d332f70fff009f75f6",340,"5d53691d890f48a3207b240fdf17c2daa0c6001e"],
  ["0001482981","a09cbdf5a9cfc854d6efdddee76e805b3e82f457","713f1e020a2a0db994c8b09a96aef81d017491f0b2dca0230bf3820fb8c00d75","68b4e1d98cbcd0b1286b659eeb49aa9115124a9b6f712d99432ac6e98ce74684",341,"4696fb73abd82b43352155ce5593e718be6db179"],
  ["0001483994","d66dc03709cfd9788004e43736c26f3265bf4802","2029161d9825d224f2fd8d824536b7d9ffcd40ecbb52eaf513ec0d055cf3689d","69a2185d647ca42189cfa01b7477a3d95cff275da1ff592a3137ca6c5d14a740",342,"35e9302d6278e1870a5c17fcedfcb49e639f29c3"],
  ["0001493594","550ed0875deee467c0eacb65c0ef257855e20867","428f1321536f6d37b42b4e06e7e5da8bc7b13b1a747570641736197cb8da154b","a7e947bc41281020fe02aa3e007794108591877e6512cb674c3f47137817b4ba",343,"828c0083f15f4fd828a978b11f5dd8edc64ea48e"],
  ["0001494259","02797854ffb6f4562dcfdf59d2778fc8ec6f8486","d3b181fb1a44701e118965931c9a70b4cbc7f5874282126b2930f86dd22e3fae","c10401f95f37976e516896376d864b4b0644a760b43c6f1a347745e4998e1a11",344,"3d990f8e02c3248d87c6ed1aea2bb6170041b65a"],
  ["0001495932","fc488722db19cb2846287c6b2961ddaa82bababb","b050acb169effeff0f6dda4385eac56df7f00468f9275777dbaea1ba40cc6235","ac6086cd3fd52077477d2d66fbfa1e792e52faadba547f29f43975565f99c6c3",345,"72692ef3122316d2bab27ffe8e7cff60abe48151"],
  ["0001507079","bca1f062e3704336e5cc85de6bc7838bf1197f24","e03306e647379a9b4f3fc7f6a3378cc56c1e8dd09c330e596ead3ad313b40788","3550c78485d4504c00d32289eda2096aaeafb89b9ab82a4840b3f599d361fcce",346,"2f819a38102da8a82ce9b4578e4e8ebb52ac59c7"],
  ["0001513761","0b9fc5b26665c03e4daae51a176b563ab7d92609","a10cf552200efa0416f8f01f82b0f76091a4c4aac3277a5e9f2a7256d36f480a","0013abbbfd35cdbac0dddbc88a6cb51202442bc29b543a4d79862ea36556cf9d",347,"eccd07b9f400b92317a146440c49db79c3c87616"],
  ["0001513845","fb51d074332ecadd89ce94e86c32db15984a4ef8","ebc9f78e1f9ca699d7b6a1811e9e2bef2b047b9bef8528e35711c15f9034b654","8236abc9dba1002522710e022706fe121c1dfeb77b244a28656b87f64a869c30",348,"bfdbce5ac5bf109f8c5adc4d040a1904411f0777"],
  ["0001521036","a7079a834148bb4192d355d5d2c750d02a684698","e653e59371d75923b86f167cdda77fe6e4b91f1dc5a22f78495b022b28acd435","8244aa5ed27b51005fce11a723438ef7b188a8b6a53ce62d923f963b0bc9dca7",349,"d4160389fa4bfaa0821f7fb156daf1b9be024c36"],
  ["0001526113","73643e4a0adee38ed96f6f3558b44782b5508b92","c59c45a8f180a582b6281f1e132b47f2e74d20386e7e7f682694cb8660c6ef48","cad2cacf8b141a8a8e543847b2dddf6d24941820b6e2176dfdc862213f452a1b",350,"8681b553e0e3d7444be17db9b6ef4f426baa7adc"],
  ["0001531152","02bbf96010e3410e2fc5d396ddb283ba38700365","04a09f11735e2f8f2cff8ed05ed9b48c3461fe636ff822651fbc0443d42e9f6e","8250bfe77207bc38fb61faede2728750a0ef8017714ed9d12125879746936bee",351,"8c9c4037dd5e377986c138013ef976381c96b330"],
  ["0001539838","d9ef274b215ac733f606f0e5b139ff0a899d3943","cdaf83a8e666db6586b0370a05fc54b0158b9d982224587dfeac669145e7b85f","6fdb6d7a8a59e275e39aea4bc5b34175a6054f282789917e5444769154bbeff9",352,"7eae5ca5329f4e0397d9e79600d068fdd5a1b506"],
  ["0001556593","887903242cde49d8ae074415004d1ee4b919d3a7","5a8ee6d62d5810ec70bff4d50fc8f811b0e172197bcd7807b4bbf261b05a46e9","de1ce31beee56df6fccca98e57c69e2cc964e5f1d78589f6d0c68065165e2bb2",353,"122656f43746cc9ab247b71a53fd3bd7efc69ed8"],
  ["0001559720","f2af3fa26e132f71327b557e084a1aeedeb98301","ca556224a5273654dc6864040a0b8940f343025bf8d00eee049cbe70eb742791","631854719ea901390d38077e897b8900c4a1b5371f0d625262df5f90cfbe3738",354,"2e3a8fbd7aeb1f88215f5af43c8a93be3b8fdfbb"],
  ["0001562401","c2745aa1dc7d59b9ec700b6a81d913e5cfe05a04","2923bb25cdcaa323bc7ab9b94c142e54fc3fcef05dd6446c4477683c6a03d3fc","4134d902cca4445dd29e2594615127acfaddeafafeff2b83dc160f69c6ce5266",355,"b63eb646386568b30e9c56ed1056e8133ef394c3"],
  ["0001571123","94e3e332cd76c7de141c19ea89d0c97f5e570760","cb47958b2965780063a2ec13c11b83668ccbaf988f3b16a94b376040ca471c77","c6a97e78738815d91b908312d1e9a600450ccecc1a8b2c3115e630b6ebda630c",356,"bfd02a208aac582510fe65912a138e3447615a59"],
  ["0001579298","2c3a0b331f7dae0de39f0ea721b23cf6a605d739","140b9d582c80b6254fae36348c30a1f8b89574adc8ba2bdc4126c85486fad17a","3fd27d5d1dd2541bbcf68532ecc3a99e3ac3131697a3b99fba7a3729c756e00a",357,"fe275d8331dd2f1d9cff2c9e36c5ba52c0d34b15"],
  ["0001580808","a20b2b1c7467cb0d460f7d7ea2eb277c289157f4","256c243d36c8ee5227be68ba748969ed902d2ee91c30440fe059d16f1e7bf896","bf6be625c23e76cdfdbe0084e76547874cf0ced1171bc7e0aea2e863e1392a20",358,"de9b5cd36aa3ee8d27555a7c0444eee1165343d7"],
  ["0001590717","c6652e0d053e763f72ce034364f11e0b22ab4f51","04a066bd035ab9ec8b3f9bf8e8870ef5573f0bfd4c44a0855b10b882a9d9857b","846b730fef29c3c79c9d6ef3b6395a08dc79d4eeac1c308b0bde3123bedc28a0",359,"6cd1775e9331fad22105d8a3bbb4efbcce25901b"],
  ["0001596967","498586d7ea30c0607f5faf17fa97f19bc879526c","349ce63f6e170f11860f1b7d94c6471b87e51656740a5a94013568ea2dc368bb","27020a40c1371700f149656fb9443b2e746528378d030675aeecdecdd6c08f8d",360,"997adc0a43912d0930bc75d7196e0a6d8b54c29c"],
  ["0001599617","3e89c32c7aefc9abed40b51ed2ed0fa27bec072e","0210b0ec522372a87c8b5ec581c7246caa4834eb264421c8e2dee0287ee9c7c9","7d888212dc650c7f89ee79b28ece594d18f0d1e77a5e59f570d81589d0ee77d1",361,"fd90bf5e9aa76f1e13cd147737cd18583e173765"],
  ["0001601046","57962dd3a5d6e6319edee31011e050375b3efd09","c5f810a159eb404cbb15e1fb8e91770a3a29f7d7b9b042a665fd46f3e670bff3","f94e13166f067570bb7553737b4f1bfaa563f9406202b926ce8f252f1e8a2623",362,"cbc1e970936ff2bab69ef17f350a27b76be53a18"],
  ["0001610520","23ea7d01e82df6ec52036df433740bbc5b3750e8","107a29ad3bc965d225130f1ee0bf1b856f0b38a0b32a781c6d029b65e75b8ec6","91ef28d189fcd6fed836d9fa8a92e6ae17a9fdb1415f2e01998e4115f4e4a993",363,"9af903e698351232b507015da8dc01f2fdf4ef82"],
  ["0001616000","d12de2805ca2efdc29645cc9ae955723e9984838","f796cba77797039cc04bbb22fbc372b01a061ef3a4bb813a87194200b521ede5","10e6aa34ffe49d5097f761635a8f9706b90039d2922de6cc7ce2e756e3b7c378",364,"4ad0bf274f49ec0179fb87beaf9bd3c02007e909"],
  ["0001616533","27915162e62e5713b322f5efa1ee5200d9862435","9901c80cc3e71e167cf43d6b81bdf57aa5c29947f296211b6848779d1777845f","eb61ea17b65e4b8b8a24f0d8e7059afd7158c5156fd167b50b4cd8d22a034b96",365,"84e755fe9387eaaff3ba51eac3c008093a082ec3"],
  ["0001616862","2db66169ceaa9c0ad6a093632d0b723bba58782a","dd1326ddba9287304d9eabf6fa84ae32a6e03bb466309a98518996a6e2b2df09","51949daa597e4895963a65b2d5b247dd4a73d12c5699e2f438da5db9992d35ba",366,"2d37f611cc8d5607507e4a78856936e3e70a7663"],
  ["0001623925","eee7733b62236cb53872b06ade9a643745402aed","921e95c4277c0b23ccff9b8b88118dc7fad06a3abccf33c535aae0e6d5d9cfca","21d36d3148a15b0e4ac1672d5b54a1a892f8471af0d3df07354d655de54919a6",367,"2c0c8934dbe5e68ae415b129024bc351659a95cd"],
  ["0001628369","36821a5b0a345a233b21364551dcf3971a68337f","25f5334ea24cae22aa6e7fa80326f03651c2b2282213823af90d4f58c1ddc0b9","2201e9f9dab44b6c8da5386269947c32f5aa1e2a7b08ea64975a53789bb3b059",368,"cde8478ab557a0f79c79539c797cd666f676c9b8"],
  ["0001629019","10c89d1f7aac415dca3d30614ff0dcf9af35217a","dc3382dbdaa662e78386d3fb91e44ffc82be81c8604150167cdab8f7eb7263c3","f39b5c35b2b812ec80e8842fe03aa92a62b201054a1a1c099dc4e3776b38064d",369,"f4925535ac421295f3193825b2042a46b8b39412"],
  ["0001633978","dcc244346c5c27bad33324a53db8044f066e9641","2b44dda06681085cf4f6c02a80f82a8ed9f4234444542fa7c19f981174739dff","d398e9b1d0c38b5b75be54b75069f2e429b773a41715da19530f8c9d02eaddf7",370,"7d8ea9c6d08cd9568f5d395da299992857d644ae"],
  ["0001635088","25736366c760e2a9b3d6e8979cdf2917aee26968","d6ca3e5d1da15a0dd68c3b7fd34dee86ad190d4087dd3d9156aac5b4fd4d283e","a26528607aabe2695010df977790f72f843cee82015aa848fd2f276f4422c574",371,"61601210e92cfebb9ef56172de08e9d9eb80fa86"],
  ["0001636222","4602f5c7553397259a7e3f2b85206ac075442050","88eed1f2335694a031f3b6a49f73049dda620aef5768a2a9aa755e826a463501","8e16b27b6bae474ad01b8b26855594f4fe9ec6e03fbed69e5eef40f287ab9f51",372,"dff7702963cc0e68ea341abf8c40bb6d96e07d08"],
  ["0001646972","ab6e65a4c049a2742fab2f084ba0c129b79e402a","0a815231f9e5e22781ba543e475457fdbc9ebd7c732056b2c3d6acda964e7798","febf06d9e359f79828e0d7bb48f0d107ad437db59f8fcac9d95e25c9ad391a10",373,"3cc00aac793568a18e0edc12abcdb69debc0482a"],
  ["0001647088","2574198d0c826de950236eff8184450dc869ad66","28813908450ae319bbfed45aecf984ad41073e80647598a70962dadfcc17ef0d","e70ab5bdd805da8a684942397952a80e0f7dc4d68dc0987d33afbc52b0abab9d",374,"79b871ca993d437f838b2b3e5637394203cc36dd"],
  ["0001651308","10ee4e15f9c7f32426304e9c88d9923429a64461","efcfc50011ff0d09f44c7746df3e15926a10f2b3c3bcdaac635b5935361128d5","8bd82f0cb979d265a32c8328ebbf95426c5435012d92700fa0bcad385b7305d1",375,"101220fd8d0105782937fe37fdf12c5974eefada"],
  ["0001652044","85370d57e6b213875d7ef751add7f262b8608dd4","a4d803d231e003ca44b80905ed77d29ad8c6c0a34190cc93e43683d21e247e9f","9fb020e7aedccedf14db9ad31ea8ce022d60a547c75095b4a9f4cd9fb8d974a9",376,"6ad085ce4a42113137771d604772f78c3813d313"],
  ["0001658566","9a960eec5052a01ef6cc1ac1575af2b1c8b8afc2","d60f6b14f110db129dc7a8bb71c9cbfb4e575c3999d6ea7ae0df59bccf0dc9ab","dc35d29798b8a360338bca789baff3f825c346053febb3405cbabad603ec7392",377,"ceda1a15b87abb45b5c41c4ed4b0d49b67e987c6"],
  ["0001659166","bcefdaaa13ab9b84c76622f6de0d0c1e2fb6b0b2","e894c277caa39a009035478e82aacf4097eaec1dd9de6bedb8920f9a3fd43273","4b5aa7f06d4584f6056e6b5a6539e65acea8decf3187fda4a60b391f093343ee",378,"82747cb6e16e5f52028a860af5f8b8c03403d2f2"],
  ["0001665918","e7cc63c20979014f14ca23d86e13ab09fa9bee78","6002f8f9bde1b78cede8496261ab7764be5e9e748348e37e57e05242937e504e","3b1b8c7f6e23b6d4a488e410f830325e31c2886a463202da9dcc2add129b3d21",379,"ba093e0413a932e47241328bd867a2f66cc5ec76"],
  ["0001666134","cc312445151974cfb92c39b7b8973ba805560e1c","30298ff423167e3dffc4bf8266000167134e58c31ab089cffbf5cf2906010f3b","4803840780d82f1ca796a9a61dad9c51e67be3ae75358bb50afcd3e1da1bb997",380,"66ac116ceb25c0db55d7a1d9f3ebc3859778fa00"],
  ["0001666700","fe1634e469c10731bd8fb5e31ab499be61c9ee48","edf955b9e78745db9db96a9f5829e122123fc555fb4caf3b672530ada94ecddb","615eb4da0d9a73b299fbace72fe1e02eae8a69e95ee194386c275ad8c1fd0d16",381,"dc95c87242bdbdf8ab2fc4022ddbe9f3bd3e2ead"],
  ["0001668397","16b50059d2274ef6f76f496a07fc67c2b3a699bc","d51cb37280f6147c56bd382bae531dc42baa93e09b5f54acc6e06df455568a5d","32fe073097bc982bb946a54b72ac6c452f6d48d855b03ce3e0a72e5d2fc07e19",382,"ca76230c607b89ba8ce07c90020fb78309101007"],
  ["0001669811","86950b9f147387193dfa9c339d87581a9c2cd0ba","1de3a38a99b31cc194f39bc8fa90d0376787dc0d0774f19847bd9e0c3c198fa0","988dae7c05d188a3a8da238132ea98249773fdf48e1097e571f273fc087c8b7a",383,"47ec0cd4d098b2960914b32db40dc962ecc5a8c4"],
  ["0001671933","6fb0dba19b6e71af2c03425c95bbfbacba7af46a","3dcba17da6b25bdec9c917f3e3cfc2be40449103e9b13893ec78c87b15935511","f0066a56e884cbb615615849022536f3feacb39ca71ad990eae85f3f70187c28",384,"2f8b64739c4cf26127ae4485d080250f3ba8989d"]
];
const ok=(x,why)=>{if(!x) throw Error(why);};
function date(s) {
  if(typeof s!=="string" || !/^\d{4}-\d\d-\d\d$/.test(s)) return false;
  const t=Date.parse(s);
  return Number.isFinite(t) && new Date(t).toISOString().slice(0,10)===s;
}


const directoryPin={blob:"2c652a3b5df8ce7f042d78b854cd3ad1f004e081",sha256:"0033713e7ea05deac80c2714142749f5b7d67a71e887a2e1eb5d84c0d4b7c2fa",
  retrieved:"2026-12-30T02:40:09.959241+00:00",associations:7596,issuers:6019};
function directory(io){
  const raw=io.read("CapitalSignal/data/fundamentals/sec_listed_universe.json");
  ok(io.sha(raw)===directoryPin.sha256,"directory pin");
  const d=JSON.parse(io.text(raw)),ids=new Set(d.securities.map(x=>x.cik));
  ok(d.retrieved_at===directoryPin.retrieved && d.securities.length===directoryPin.associations &&
    ids.size===directoryPin.issuers,"directory denominator");
  return ids;
}
export function calculate(d,cache){
  const b=prior(d,cache);
  for(const row of b.metrics)row.key[6]=row.formula_version=version;
  return b;
}
// Keep rank continuity even when a cache refresh changes the sorting order.
// Reopened issuers supersede the earlier review for this definition only.
// Directory membership is a coverage test, never an as-of data source.
export function select(io,census,issuers,quarantined){
  const byId=new Map(issuers.map(x=>[x.cik,x]));
  const rejected=new Set(quarantined.map(x=>x.cik));
  const selected=[],index=[];
  ok(census.length===facts.length && byId.size===issuers.length && rejected.size===quarantined.length &&
    byId.size+rejected.size===census.length,"review population");
  for(const [i,c] of census.entries()){
    const b=byId.get(c.cik),[id,git,,,rank,old]=facts[i];
    ok(id===c.cik && rank===c.rank && c.changed===(git!==old) && !!b!==rejected.has(id),"review identity");
    if(!b){index.push({cik:id,rank,status:"quarantined",numeric:0});continue;}
    const numeric=b.metrics.filter(r=>r.review_value!==null);
    ok(b.metrics.length===35 && new Set(b.metrics.map(r=>JSON.stringify(r.key))).size===35 &&
      b.metrics.every((r,j)=>r.cik===id && !r.exportable && r.value===null && r.formula_version===version &&
        (r.reason?r.review_value===null && !b.dependencies[j].availability:
        Number.isFinite(r.review_value) && b.dependencies[j].availability?.last_input_filed_on<=vintage)),
      "review slots");
    const ready=numeric.length===35;
    const bytes=JSON.stringify(b)+"\n";
    if(ready)selected.push(bytes);
    index.push({cik:id,rank,status:ready?"full_cash_review":"partial_cash_review",
      numeric:numeric.length,sha256:io.sha(bytes)});
  }
  return {index,full_issuers:selected.length,full_sha256:io.sha(selected.join("")),approved:false};
}
function build(io,selected) {
  const listed=directory(io);
  const issuers=[],quarantined=[],census=[];
  ok(files.length===64 && facts.length===64 && new Set(facts.map(x=>x[0])).size===64,"denominator");
  for(const [i,file] of files.entries()){
    if(selected && !selected.has(facts[i][0]))continue;
    const raw=io.read("CapitalSignal/data/fundamentals/read_projection/"+file);
    ok(io.sha(raw)===file.slice(11,-5),"projection digest");
    const d=JSON.parse(io.text(raw));
    ok(d.issuer.cik===file.slice(0,10) && d.as_of===vintage && d.generation.normalization_version==="3.0"
      && d.generation.source_revision==="a2b617cdfd686b9ca6730324fb89acb01d715962","generation");
    const [cik,current,packed,decoded,rank,old]=facts[i];
    ok(rank===scope.start+i && current!==old && (i===0 || scope.byte_deltas[i-1]>scope.byte_deltas[i] ||
      scope.byte_deltas[i-1]===scope.byte_deltas[i] && facts[i-1][0]<cik),"delta rank");
    const gzip=io.read("CapitalSignal/data/fundamentals/companyfacts/"+cik+".json.gz");
    ok(io.sha(gzip)===packed,"cache digest");
    const json=io.unpack(gzip);
    ok(io.sha(json)===decoded,"cache bytes");
    const cache=JSON.parse(json);
    ok(cache.cik===cik && cik===d.issuer.cik && cache.source_url===d.issuer.companyfacts_url,"source");
    const errors=[];
    const periods=[d.views.annual.statement_history.periods,d.views.quarterly.statement_history.periods];
    const fact_count=Object.values(cache.fields).reduce((n,list)=>n+list.length,0);
    census.push({rank,reopened:rank<scope.start,changed:current!==old,cik,fact_count,listed_as_of_directory:listed.has(cik),period_counts:periods.map(x=>x.length)});

    for(const [metric,series] of Object.entries(cache.fields)) for(const [j,r] of series.entries()){
      if(!date(r.filed) || r.filed<=vintage && (!date(r.end) || r.end>r.filed || (r.start && (!date(r.start)||r.start>r.end))))
        errors.push({metric,ordinal:j+1,accession:r.accn,end:r.end,filed:r.filed});
    }
    if(errors.length){
      quarantined.push({cik,errors,reason:"invalid_period_chronology",admitted:0,exportable:false});
      continue;
    }
    if(periods.some(xs=>!xs.length || xs.length>8 || xs.some((s,i)=>!date(s) || s>vintage || i && s>=xs[i-1]))){
      quarantined.push({cik,periods,reason:"incomplete_or_invalid_period_axis",admitted:0,exportable:false});
      continue;
    }
    // A stale 20-F-only axis can look like a quarterly series of year ends.
    if(periods[1][0]<"2026-01-01" || !d.views.quarterly.statement_history.sources.some(t=>t[2]==="10-Q")){
      quarantined.push({cik,periods,reason:"no_current_us_quarter",admitted:0,exportable:false});
      continue;
    }
    if(!listed.has(cik)){
      quarantined.push({cik,periods,reason:"outside_current_directory",admitted:0,exportable:false});
      continue;
    }
    const b=calculate(d,cache);
    for(const row of b.metrics) {
      ok(row.value===null && !row.exportable && (row.review_value===null)===!!row.reason,"leak");
      if(!row.reason) for(const id of row.input_ids){
        const s=b.evidence[id],r=cache.fields[s.cache_metric][s.cache_ordinal-1];
        ok(visible(r) && !s.conflict && !s.revenueRivals.length,"unsafe source");
      }
    }
    issuers.push(b);
  }
  if(selected){
    ok(!quarantined.length && issuers.length===selected.size,"partial cohort");
    return issuers;
  }
  return {revision,version,vintage,scope,review:select(io,census,issuers,quarantined),directoryPin,census,files,facts,catalog:{...catalog,
    cagr_path:"Require all fiscal points positive. Hold crossing and zero paths separately even if both endpoints are positive. No interpolation.",
    comparison:"Quarterly YoY needs four successive fiscal steps of 84 to 98 days without gaps, one annual boundary and matched cash and capex windows. The later directory is only a coverage filter.",
    availability:"Latest official filing day of exact selected inputs. No inference of time of day, historical availability of this cache, or consensus.",
    history:"Evaluate only real available periods. CAGR needs n + 1 annual anchors, TTM needs four quarters and TTM YoY eight. Missing windows stay null.",
    source:"Index 9 overrides issuer URL. No non-Companyfacts exact mappings. Frame only from cache.",
    bridge:"Prior FY plus current YTD less corresponding prior YTD or full FY. Require strip equality, period alignment and matched cash/capex accessions.",
    vintage:"10-K/Q or amendment filed no later than the pinned cutoff, valid duration, us-gaap USD and accession. Hold other forms, conflicting revenue definitions or later available inconsistent comparatives."},
    issuers,quarantined,admitted:0,approved:false,exportable:false};
}

export function prepare(io){return build(io,null);}

// One complete period axis per packet. Issuers may recur, metric keys may not.
const plan={
  "annual1": [
    [
      "0001396009",
      326,
      "2220ce3f0f33cb155e4299b480432eed2cd3b3f0469797975e1a4f6c35c22133"
    ],
    [
      "0001408198",
      331,
      "a30d4af57bfc7aedfcfb69564b9c6a51053a2ea5e9de72323d8d0220bc9105bd"
    ],
    [
      "0001413329",
      332,
      "efa5801162f614572e4b380dd4d988383614559045858822c3e8b9505a9493f5"
    ],
    [
      "0001463101",
      337,
      "a82ef308ba15a5ad202159f3e4aaf8f50441afd9af349ed8d637d1b36041d9b3"
    ]
  ],
  "annual2": [
    [
      "0001494259",
      344,
      "1720f41823e6e22cb764a57572250c6ba2a78fd4ce7bd2168f4ee4aafce7c5f9"
    ],
    [
      "0001580808",
      358,
      "544caf2cbef8b14c4b6c03a8e9e732f53c69f8eaef88cfe022bbc5ab146052f8"
    ],
    [
      "0001616862",
      366,
      "d24447948b17da5c50a76aa74ad4b0146d72370ae3b0a13a503cbbbdadfd8e29"
    ],
    [
      "0001659166",
      378,
      "d6e566debe72465ca126b92eb02a28dd09b4a37c36144b4216dce333b0f2af9f"
    ]
  ],
  "annual3": [
    [
      "0001666134",
      380,
      "eb2578fe75ed3621581f735876dfb2fa26993fa9fca107b1890a4aa0b12778ea"
    ],
    [
      "0001668397",
      382,
      "dff56eb620338b547dfc7a9042b8fd7c523cb2d2e59b37d5fb523c625a4e804c"
    ],
    [
      "0001669811",
      383,
      "970461aef30f671475aff4afeaf6d5b684cbd79b1e501ab7d994baf27ed99e99"
    ],
    [
      "0001671933",
      384,
      "d974834e0b4cd4e6b481712d98adf08e08c71146093a696b10922ca487af1a8e"
    ]
  ],
  "quarterly1": [
    [
      "0001384905",
      321,
      "20889ff99e67078c0dfcd9f06bb35b7185ae9ed1194204438e50f7d62e416e64"
    ],
    [
      "0001396009",
      326,
      "2220ce3f0f33cb155e4299b480432eed2cd3b3f0469797975e1a4f6c35c22133"
    ],
    [
      "0001397187",
      327,
      "dfecc2070c98516c2918b08c3db5afa7bb0ecde03736d6eac55500cd9554f2a2"
    ],
    [
      "0001408198",
      331,
      "a30d4af57bfc7aedfcfb69564b9c6a51053a2ea5e9de72323d8d0220bc9105bd"
    ]
  ],
  "quarterly2": [
    [
      "0001413329",
      332,
      "efa5801162f614572e4b380dd4d988383614559045858822c3e8b9505a9493f5"
    ],
    [
      "0001474735",
      338,
      "96fc29ac8e427b4ca60bf4119682eee3b0d9ebe83c3cef2c246fa0ab926bfd1d"
    ],
    [
      "0001494259",
      344,
      "1720f41823e6e22cb764a57572250c6ba2a78fd4ce7bd2168f4ee4aafce7c5f9"
    ],
    [
      "0001571123",
      356,
      "1068b0af3877d008cc4db8bd1d636a4854c85196c0cfd6e65c2a7107c0c7479b"
    ]
  ],
  "quarterly3": [
    [
      "0001580808",
      358,
      "544caf2cbef8b14c4b6c03a8e9e732f53c69f8eaef88cfe022bbc5ab146052f8"
    ],
    [
      "0001599617",
      361,
      "6d47af8457b6024ea4aed6bd28c8e1f93f86b71b420d61d93898e0362a1f29eb"
    ],
    [
      "0001616862",
      366,
      "d24447948b17da5c50a76aa74ad4b0146d72370ae3b0a13a503cbbbdadfd8e29"
    ],
    [
      "0001628369",
      368,
      "4dd9bf1f81ee03448a143bc807ea45120fdb7376eaa33f776587967e288d4a0b"
    ]
  ],
  "quarterly4": [
    [
      "0001651308",
      375,
      "bcb8d5f65953bda21319a71104fe49063360873535e471a534c93790a259f2e7"
    ],
    [
      "0001665918",
      379,
      "f93da2b4e711b0a3b78851f952ee5a2dbbaccc93d1c7790dbd223010ec814d99"
    ],
    [
      "0001666134",
      380,
      "eb2578fe75ed3621581f735876dfb2fa26993fa9fca107b1890a4aa0b12778ea"
    ],
    [
      "0001668397",
      382,
      "dff56eb620338b547dfc7a9042b8fd7c523cb2d2e59b37d5fb523c625a4e804c"
    ]
  ],
  "quarterly5": [
    [
      "0001669811",
      383,
      "970461aef30f671475aff4afeaf6d5b684cbd79b1e501ab7d994baf27ed99e99"
    ],
    [
      "0001671933",
      384,
      "d974834e0b4cd4e6b481712d98adf08e08c71146093a696b10922ca487af1a8e"
    ]
  ],
  "ttm1": [
    [
      "0001384905",
      321,
      "20889ff99e67078c0dfcd9f06bb35b7185ae9ed1194204438e50f7d62e416e64"
    ],
    [
      "0001393818",
      324,
      "032cf954cdde41633af8de410cc0917a6880f5b88806ccf4817cab0234b5651a"
    ],
    [
      "0001396009",
      326,
      "2220ce3f0f33cb155e4299b480432eed2cd3b3f0469797975e1a4f6c35c22133"
    ],
    [
      "0001413329",
      332,
      "efa5801162f614572e4b380dd4d988383614559045858822c3e8b9505a9493f5"
    ]
  ],
  "ttm2": [
    [
      "0001463101",
      337,
      "a82ef308ba15a5ad202159f3e4aaf8f50441afd9af349ed8d637d1b36041d9b3"
    ],
    [
      "0001474735",
      338,
      "96fc29ac8e427b4ca60bf4119682eee3b0d9ebe83c3cef2c246fa0ab926bfd1d"
    ],
    [
      "0001482981",
      341,
      "97890485953dc45e898f23f82cfce6dfde5ee0811636debd6a5d220c45f121a1"
    ],
    [
      "0001494259",
      344,
      "1720f41823e6e22cb764a57572250c6ba2a78fd4ce7bd2168f4ee4aafce7c5f9"
    ]
  ],
  "ttm3": [
    [
      "0001531152",
      351,
      "53974f315cdba3c86d71081eb09b219dc1e11c7ae9ce79eff502d328320f5aa3"
    ],
    [
      "0001571123",
      356,
      "1068b0af3877d008cc4db8bd1d636a4854c85196c0cfd6e65c2a7107c0c7479b"
    ],
    [
      "0001580808",
      358,
      "544caf2cbef8b14c4b6c03a8e9e732f53c69f8eaef88cfe022bbc5ab146052f8"
    ],
    [
      "0001596967",
      360,
      "46f1893e7e7f3e5ab23265b6ffffb702ea3b967fdb21cd45271d713aa179ccf1"
    ]
  ],
  "ttm4": [
    [
      "0001599617",
      361,
      "6d47af8457b6024ea4aed6bd28c8e1f93f86b71b420d61d93898e0362a1f29eb"
    ],
    [
      "0001601046",
      362,
      "95820edae739cf07633f3540db32da2aeca1f3a5c4c951b5b2df30a9bc492de8"
    ],
    [
      "0001616862",
      366,
      "d24447948b17da5c50a76aa74ad4b0146d72370ae3b0a13a503cbbbdadfd8e29"
    ],
    [
      "0001628369",
      368,
      "4dd9bf1f81ee03448a143bc807ea45120fdb7376eaa33f776587967e288d4a0b"
    ]
  ],
  "ttm5": [
    [
      "0001636222",
      372,
      "aa71355f185111afd12fb060cde877a1cae7cbee657deeabe6fd662218212bd1"
    ],
    [
      "0001647088",
      374,
      "58fee1c0ef84b9a77ac7dff77d1bfda47ce42c8ffd48f272da1e1a8977fefb96"
    ],
    [
      "0001651308",
      375,
      "bcb8d5f65953bda21319a71104fe49063360873535e471a534c93790a259f2e7"
    ],
    [
      "0001652044",
      376,
      "f977ea134bff2b5850bf8cc9bba5f19a56e0c0b4d22bf90c6bb6378ae44d1c50"
    ]
  ],
  "ttm6": [
    [
      "0001665918",
      379,
      "f93da2b4e711b0a3b78851f952ee5a2dbbaccc93d1c7790dbd223010ec814d99"
    ],
    [
      "0001666134",
      380,
      "eb2578fe75ed3621581f735876dfb2fa26993fa9fca107b1890a4aa0b12778ea"
    ],
    [
      "0001668397",
      382,
      "dff56eb620338b547dfc7a9042b8fd7c523cb2d2e59b37d5fb523c625a4e804c"
    ],
    [
      "0001669811",
      383,
      "970461aef30f671475aff4afeaf6d5b684cbd79b1e501ab7d994baf27ed99e99"
    ]
  ],
  "ttm7": [
    [
      "0001671933",
      384,
      "d974834e0b4cd4e6b481712d98adf08e08c71146093a696b10922ca487af1a8e"
    ]
  ]
};
const sizes={annual:17,quarterly:12,ttm:6};
const pins={
  "annual1": "dd0b4a34941b96c71aed4c86f44f53c08ecd0f3faec4eaa0719d25008a2f69d9",
  "annual2": "42093461aa782f6012c587beb3ccc6224845467613ba3fa48a8a0747490db75b",
  "annual3": "660a838fd8cd7ef83151731052855032d893613c6178b936b961b0fea8d664ea",
  "quarterly1": "5d98a29e1b72e8e175caccf47c278e8c06718e9fb16ecce08891fd04dc838dda",
  "quarterly2": "d11d64bd57efe263e5555167c36fc4cc93faa3e1f3499bb610e56903845cd394",
  "quarterly3": "d74bd7b1f4c9545fd2faebbdad97f325f9c4275edff0c3262883c3688f787c3c",
  "quarterly4": "5279c353d8881a14779c4ae75f32edccc0b51fc744a0d21c73af289ad662c0cf",
  "quarterly5": "842f26cf5b5c6013c2c97990e3f13c6c9f089f326489e51341054812682d3b8f",
  "ttm1": "fb3a562ad9ad4a1e40d0a1a7e84e5ed683d673c09d154453351ca793c4d477ae",
  "ttm2": "919e1c58815606f3e675c1a01994336bdb3e55073145b42e81069a545005f048",
  "ttm3": "59a6e3f3db052f980f59ae4fc314ac7a5de206207176638c7791bf29925c903e",
  "ttm4": "e807b5d86a46e3f79ebc5b155a3092c3461cfc26589cd3eb41739e93d4eebf8b",
  "ttm5": "74269f8f95d1bd8d521da5b3acdbca8f3f2bb01a8fcf57ae2ec43d86a111cff7",
  "ttm6": "89adf019731ee3fcdf265c8923a2606357ea5643c3cd5958f497b82c9bcd15d4",
  "ttm7": "88412cc62918b0c9ea376a01c048085f026b0cfd5df4006b12ac7c32b788df71"
};
function selection(group){
  ok(typeof group==="string" && Object.hasOwn(plan,group),"group");
  return plan[group];
}

export function packet(io,group,issuers){
  const selected=selection(group),type=group.replace(/\d+$/,"");
  ok(selected.length===issuers.length && selected.length<=4,"count");
  const packets=issuers.map((x,i)=>{
    const [cik,rank,pin]=selected[i],j=rank-scope.start;
    ok(x.cik===cik && facts[j][0]===cik && facts[j][4]===rank &&
      io.sha(JSON.stringify(x)+"\n")===pin,"identity");
    const ids=new Set(),links=new Set(),cells=[],keys=new Set();
    for(const [n,row] of x.metrics.entries()){
      if(row.period_type!==type)continue;
      const dependency=x.dependencies[n];
      ok(row.cik===cik && row.formula_version===version && !row.reason && !row.exportable &&
        row.status==="source_review" && row.value===null && Number.isFinite(row.review_value) &&
        dependency.metric_index===n && dependency.availability?.last_input_filed_on<=vintage,"eligibility");
      keys.add(row.metric+"/"+row.calculation);
      row.input_ids.forEach(id=>ids.add(id));
      for(const k of row.bridge_ids??[]){
        const b=x.bridges[k];
        ok(!b.reason && Number.isFinite(b.amount),"bridge");
        links.add(k);
        b.ids.forEach(id=>ids.add(id));
      }
      cells.push({row,dependency});
    }
    ok(keys.size===sizes[type] && cells.length===keys.size && links.size===(type==="ttm"?4:0),"slots");
    const evidence=Object.fromEntries([...ids].map(id=>{
      const r=x.evidence[id];
      ok(r.cik===cik && r.cache_ordinal>0 && !r.mapping_hold && !r.conflict && !r.rivals.length &&
        !r.revenueRivals.length && r.filed<=vintage,"lineage");
      return [id,r];
    }));
    const windows=Object.fromEntries([...new Set(cells.flatMap(c=>c.row.windows))].map(k=>{
      ok(x.windows[k],"window");return [k,x.windows[k]];
    }));
    const annual_paths=type==="annual"?x.annual_paths:[];
    const comparisons=type==="quarterly"?x.comparisons:[];
    if(type==="annual")ok(annual_paths.length===9 && annual_paths.every(a=>!a.reason &&
      a.points.every(z=>z.usd>0 && z.ids.every(id=>evidence[id]))),"fiscal paths");
    if(type==="quarterly")ok(comparisons.length===4 && comparisons.every(c=>!c.reason &&
      c.steps.length===4),"continuity");
    return {cik,rank,pin,file:files[j],facts:facts[j],cells,evidence,windows,annual_paths,comparisons,
      bridges:Object.fromEntries([...links].map(k=>[k,x.bridges[k]]))};
  });
  return {revision,version,vintage,group,directoryPin,packets,approved:false,exportable:false,admitted:0};
}
export function replay(io,group){
  const issuers=build(io,new Set(selection(group).map(x=>x[0])));
  const data=JSON.stringify(packet(io,group,issuers))+"\n";
  ok(io.sha(data)===pins[group],"packet digest");
  return data;
}



// Full issuer groups overlap period groups. Never count both.
const full=[
  [
    "0001396009",
    326,
    "2220ce3f0f33cb155e4299b480432eed2cd3b3f0469797975e1a4f6c35c22133"
  ],
  [
    "0001413329",
    332,
    "efa5801162f614572e4b380dd4d988383614559045858822c3e8b9505a9493f5"
  ],
  [
    "0001494259",
    344,
    "1720f41823e6e22cb764a57572250c6ba2a78fd4ce7bd2168f4ee4aafce7c5f9"
  ],
  [
    "0001580808",
    358,
    "544caf2cbef8b14c4b6c03a8e9e732f53c69f8eaef88cfe022bbc5ab146052f8"
  ],
  [
    "0001616862",
    366,
    "d24447948b17da5c50a76aa74ad4b0146d72370ae3b0a13a503cbbbdadfd8e29"
  ],
  [
    "0001666134",
    380,
    "eb2578fe75ed3621581f735876dfb2fa26993fa9fca107b1890a4aa0b12778ea"
  ],
  [
    "0001668397",
    382,
    "dff56eb620338b547dfc7a9042b8fd7c523cb2d2e59b37d5fb523c625a4e804c"
  ],
  [
    "0001669811",
    383,
    "970461aef30f671475aff4afeaf6d5b684cbd79b1e501ab7d994baf27ed99e99"
  ],
  [
    "0001671933",
    384,
    "d974834e0b4cd4e6b481712d98adf08e08c71146093a696b10922ca487af1a8e"
  ]
];
const fullPins=[
  "bf99bbd84dfe53480429ecccc3e94d6e2d232a1e52c2811f99a4fb608bbf856e",
  "db6c2b4f42f269186a2244023b251088db26e0e0a7569ac1136fc21fa0a2ceae",
  "d974834e0b4cd4e6b481712d98adf08e08c71146093a696b10922ca487af1a8e"
];
export function complete(io,g){
  ok(typeof g==="string" && /^full[123]$/.test(g),"full group");
  const i=Number(g.at(-1))-1,expected=full.slice(i*4,i*4+4);
  const issuers=build(io,new Set(expected.map(x=>x[0])));
  const result=issuers.map((x,j)=>{
    const [cik,rank,pin]=expected[j];
    const bytes=JSON.stringify(x)+"\n";
    ok(cik===x.cik && facts[rank-scope.start][0]===cik && io.sha(bytes)===pin,"full identity");
    ok(x.metrics.length===35 && new Set(x.metrics.map(r=>JSON.stringify(r.key))).size===35 &&
      x.metrics.every((r,k)=>r.cik===cik && r.formula_version===version && !r.reason &&
        !r.exportable && r.value===null && r.status==="source_review" && Number.isFinite(r.review_value) &&
        x.dependencies[k].availability?.last_input_filed_on<=vintage),"full eligibility");
    return bytes;
  }).join("");
  ok(io.sha(result)===fullPins[i],"full digest");
  return result;
}


const priorPacked=[
  "86c512fb350761e9ab5c895ae506f93a1f7861262f228bf741edc40d00d9e2c6",
  "8d6b988a0e6fb9d33736d6d1189ddfce360e52971ae3ac403c4553794fc4c6f9",
  "cfde3759a030801fa6de9c8839e22936c525d874959a8293113cae187a5eff53",
  "855f651e07d3f3a79d11ef9e615e7ef6c26d832c398e8f99a28a7bf83440dd5f",
  "e408163cf950e5a57d052edfb8dbdd814d7cac608c7c7789ead8b50f1f9c84bb",
  "a67f883d03604c3a2a23c8113f9e36dd6d89f12cd025fe950e05c3d0e138e0d7",
  "7af487158eacd08e2fdcf9c8252f352d0b9f4ccc50ec64e280820cedccad61ab",
  "036297211165d677842b71345111ab0b614dbface3c8859ce2b06f3cc801f429",
  "9e45c8d6dcafe611d1e6884a2a2f297e8b2461c61a4092080698a31bf446cfeb",
  "a6f93d6ec490688683f7b59490625b6d3500ed192b09ea259b50477bd89eec16",
  "e414d9af06e38e2b15bd8e51b414233dd932356fcc1623d42f57863e81eb3c67",
  "3b333aa8963ff2d40e2bef14591eff0b4dccdde482302c46f2e5301009d6c363",
  "5a5c6ee9ecd1ffbbe857299886705ea2c3b5d244ffba2e07289a41d27e76a07f",
  "648aeaaf62e06018c9c0ba132dc6186b7a1c41c34ccd29234c9557efffb2c954",
  "63981c4a4c2c11bb364d0fd56b6f6b841372523b342e8f81a43dfb1150058b4b",
  "ce4f0e1a7f92968b8f54f449f1f2866bb69c07446ed6d5874c7abdf1c2681cfc",
  "8f32333f15b042ab5d7ef68a7f49a0a1b3f2c386d6d17112132125832fa8dd5c",
  "644172b36448e29dcae65767ddb55f84ff7c7b5f63c2dc481eb8deaecbc8d23c",
  "7ff443303bfcd3c9852fc46c1e763aef89c479ba90cca35c9c4e599101c4d42a",
  "d899a4447ca7ed593beb3e3732eeb140467072b4817a0f571c31dd1ed899a51c",
  "bd2dc6fe7f4b8a5682bf8b597c61f38a656f54ddd9151c5fe0e7f7d5092241d0",
  "f044a766c2b7d978c612154ef32b547681ebe906c8f79f3cc71ba2f522d83239",
  "6965ed86f5679c614816781f060418be6357b650b78d4f36ba6070c971cfbf5b",
  "708bc745a934e561c3007a745e9125629d747b40ae2ce7776079d4d24648e0f4",
  "c1c457974a1c49430f427a1f64bdf6dde4bf80625c51dd70f9cc0e8eea889d9b",
  "4242c40f3300afc7ffea1324719f123e262cd6ceb60c39baf17870af18b6939d",
  "624adb6198731e62b1d9c140bf67a16a195192b45bea7e99fe45af620d5a539a",
  "b7d16e447bcaaa61d7c0c5c60ea7123f063941d6da66470a5f1aa6f5672ecdb3",
  "17290a3c24d589aad89e0b2f6d2613abce19463af18a72f9a685990677fc1598",
  "f9de44048b0049313e8cd51d9caadd7372f1e3f876453883ac7cf88d8c424b73",
  "2a9e224f76f29164fd67f52cf6ed30d24c37bb9dec11af5cd775bc7d2455bf77",
  "d38a24b1fa9db29d5d39e75ebbe66b28096ebc2afcb65064c7dc6876e6dda54a",
  "b70d15f7f7d37c96cc852c22669a19e5ebfc379a2a46cef3a7c8c3cb089c005f",
  "ee3177211ebb7649693f82e5bfafbdfe5f8c363d8cbc64a19250f47a0f8a1c5c",
  "b0bafe2425250f32a72c425df622cfef41e7be4326786ae28795059fe9ec7068",
  "431c80f4cabb7442b7f8240a8bcb0d762242d7c959e74a1455d42dd349af9e7b",
  "2b9bc139f3b2b7feda741eddd45bc1f204bba9ae2d6d05bee968e0b44aa1649a",
  "abaaa1fecae30c2a52bd4259ea7b52e9a6435eb75444ebbf43e3544e50de0e7b",
  "faa64f2abd8b15ca4429424307a7e78b2b96c1efb12509f3740ff782c510038c",
  "7669d2174fc190414c5a641edd6cb85a332fcccab6d5139f52faf5e3820f6f48",
  "9a1ae103de3c8ad3cad1290b9065c61a857e24fa379f7eb0f6d12f2cdbab65dc",
  "8bb81b4b5ee7042aa8d379676d61b8df470538be419f87d277d58b5037332529",
  "ab35a34355f7686d4fc4b4465609b1155c0bd93d82a0b8c25482c87bd114a314",
  "12088d9badeefe0651ac6262d63accffdbaff4b269da3a2f8f65fcda1706f5ad",
  "22e8e2cb8a0aeb3ea472409c8ff89d6edf514fd4226f2f8a7ecdf0f0ac787791",
  "7f4c88a9d13e45386afaae3a967b0e0f26b6cfd3147ff1c214c3fa43cbd4a392",
  "13ff9af8ff500b8030ad6bfd10a5f52565b35bca09a42606543ff7a00f19064b",
  "d8f4f07d78b42508217aa033d4c4ec8d9729ae861d07dbf3c960012dae46cd35",
  "c54bb24edf17f9bb9fcc54dbe808718fa63b000f4c6c1bc44e87c7c33c364e3f",
  "7aad0fa96f39857104bb3732f663efe8cec1410422d045552910216bd455053c",
  "1847aee1c4c60b8c51e126c4889c549711b4ae92f9a3c858746b32e832532738",
  "809cdd917120a241991c11214689c4147b60b36417b97f899e9e22f8662fe92e",
  "3e4c3838bc4625ca10f199ada7c0dfdb838a95fe7376685a6df199048083cc1b",
  "20b7f07616b07729774551ff64e7dd6dc83b1d8b4547a5ec1e7b5e369422945e",
  "4f6b41a693450527fa4aade8007111e1f6b0f98e451f86e11af1564645b85e83",
  "f87e0b50ae4046dab9143455ccb1a5424cb15d69bec3620e4260a53898337d1c",
  "6f32ee7590c56ae04b387fa59be91ea1467fd8bd2fbe760e02ba8b44c9f94662",
  "28bc030da148f6265fdd594a59e33d4b5d993c6bf1b33bdac2b5d648e873823d",
  "38bf8018616464020252a41865ea311b1ab9d6f3bbde2c0f6a5fb0a257cd85ae",
  "b0be276c965c53c1d7535ecd4497852c797e597eb5f1dd2d2e6a3146c4f75232",
  "d2067066da2245653aede052baeef9ca45e51a584da4ed40ac3c8766f918d0d5",
  "eb9a4aea39eb28154e30173815596ec3d2b8ce2a3bc39eff1f857d91217fdd0b",
  "3b29db294e01aa8f05e916ec0f29bbbc454ae33410908c7725d57908644ae7bd",
  "ae21da61c71cb61e27348d43f0848bca0bd4668d8b32b73c3c805e7693175727"
];
export function vintages(io,readOld){
  const changes=facts.map(([cik,current,packed,decoded,rank,old],i)=>{
    const file="CapitalSignal/data/fundamentals/companyfacts/"+cik+".json.gz";
    const a=readOld(file),b=io.read(file);
    ok(io.sha(a)===priorPacked[i] && io.sha(b)===packed && old!==current &&
      b.length-a.length===scope.byte_deltas[i],"vintage bytes");
    const x=JSON.parse(io.unpack(a)),y=JSON.parse(io.unpack(b));
    ok(x.cik===cik && y.cik===cik && Date.parse(x.retrieved_at)<Date.parse(y.retrieved_at) &&
      [x,y].every(z=>/^[a-f0-9]{64}$/.test(z.source_sha256)),"vintage source");
    const changed=x.source_sha256!==y.source_sha256;
    ok(JSON.stringify({...x,retrieved_at:y.retrieved_at,source_sha256:y.source_sha256})===JSON.stringify(y),"fact drift");
    return {rank,cik,old,current,prior_packed:priorPacked[i],packed,decoded,delta:b.length-a.length,
      retrieved:[x.retrieved_at,y.retrieved_at],upstream:[x.source_sha256,y.source_sha256],
      status:changed?"upstream_digest_review":"retrieval_only",admitted:0};
  });
  return {revision,previous:"4230b703c6dd5e18a73adee7acf3ed3c94a9ca52",version,changes,approved:false,admitted:0};
}

